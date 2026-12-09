"""AI features.

FR-11: recommend opportunities and groups to volunteers.
FR-12: summarize a form's responses for the organization (exported as PDF).

Two providers:
- "local"  : simple rules, free and offline (default, used in tests and demos)
- "claude" : the Claude API (set AI_PROVIDER=claude and ANTHROPIC_API_KEY)
If Claude fails, we fall back to the local version so the page still works,
and the failure is counted by monitoring (">10% AI failures" alert).

Privacy (FR-14): we never send names, usernames or Telegram IDs to the AI.
"""
import json
import logging
import re
from collections import Counter

from . import monitoring
from .config import settings

log = logging.getLogger("beav.ai")

STOPWORDS = set("""a an the and or but if to of in on at for with by from as is are was were be been i me my we our
you your it its this that these those have has had do does did not no yes so very can will would could should just
also about into than then them they he she his her what which who when where why how all any some more most such
only own same too s t don now am want like really much many there their""".split())


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-zA-ZÀ-ɏ]{3,}", (text or "").lower()) if w not in STOPWORDS]

def _claude_json(system: str, prompt: str, schema: dict) -> dict:
    import anthropic

    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=settings.ai_model,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
    )
    if response.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"Claude stopped with {response.stop_reason}")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)


def _use_claude() -> bool:
    return settings.ai_provider == "claude"


def _local_score(profile: dict, item: dict) -> tuple[float, str]:
    interests = set(profile.get("interests") or [])
    skills = set(profile.get("skills") or [])
    tags = set(item.get("tags") or [])
    text_words = set(_words(f"{item.get('title', '')} {item.get('description', '')}"))
    by_interest = interests & (tags | text_words)
    by_skill = skills & (tags | text_words)
    score = 3 * len(by_interest) + 2 * len(by_skill)
    reasons = []
    if by_interest:
        reasons.append("matches your interests: " + ", ".join(sorted(by_interest)))
    if by_skill:
        reasons.append("uses your skills: " + ", ".join(sorted(by_skill)))
    city = (profile.get("city") or "").strip().lower()
    if city and city in (item.get("location") or "").lower():
        score += 1.5
        reasons.append(f"it's in {profile['city']}")
    if item.get("spots_left") == 0:
        score -= 2
    if not reasons:
        reasons.append("popular with volunteers right now")
    return score, reasons[0][0].upper() + "; ".join(reasons)[1:] + "."


def recommend(profile: dict, forms: list[dict], groups: list[dict], limit: int = 6) -> dict:
    candidates = [{"type": "form", **f} for f in forms] + [{"type": "group", **g} for g in groups]
    if not candidates:
        return {"provider": "local", "items": []}

    if _use_claude():
        try:
            listing = [{"type": c["type"], "id": c["id"], "title": c.get("title") or c.get("name"),
                        "tags": c.get("tags"), "location": c.get("location", ""),
                        "description": (c.get("description") or "")[:300]} for c in candidates]
            result = _claude_json(
                "You recommend volunteer opportunities and community groups. Pick only items from the list. "
                "Write each reason in one short, friendly sentence addressed to the volunteer.",
                f"Volunteer profile:\n{json.dumps({k: profile.get(k) for k in ('bio', 'city', 'interests', 'skills')})}"
                f"\n\nAvailable items:\n{json.dumps(listing)}\n\nReturn up to {limit} best matches, best first.",
                {"type": "object", "additionalProperties": False, "required": ["items"],
                 "properties": {"items": {"type": "array", "items": {
                     "type": "object", "additionalProperties": False, "required": ["type", "id", "reason"],
                     "properties": {"type": {"type": "string", "enum": ["form", "group"]},
                                    "id": {"type": "integer"}, "reason": {"type": "string"}}}}}},
            )
            index = {(c["type"], c["id"]): c for c in candidates}
            items = [{**index[(r["type"], r["id"])], "reason": r["reason"]}
                     for r in result["items"] if (r["type"], r["id"]) in index][:limit]
            monitoring.ai_request(True)
            return {"provider": "claude", "items": items}
        except Exception as exc:
            log.warning("Claude recommendations failed, using local rules: %s", exc)
            monitoring.ai_request(False)

    scored = []
    for c in candidates:
        score, reason = _local_score(profile, c)
        scored.append((score, c, reason))
    scored.sort(key=lambda x: -x[0])
    return {"provider": "local", "items": [{**c, "reason": r} for _, c, r in scored[:limit]]}


def summarize(form: dict, question_stats: list[dict], text_answers: dict[str, list[str]],
              interests: list[dict], skills: list[dict], by_status: dict) -> dict:
    total = sum(v for k, v in by_status.items() if k != "withdrawn")
    base = {
        "form_title": form["title"],
        "applications": total,
        "by_status": by_status,
        "common_interests": interests,
        "common_skills": skills,
        "questions": question_stats,
    }
    if total == 0:
        return {**base, "provider": "local", "overview": "No applications yet, so there is nothing to summarize.",
                "preferences": [], "highlights": [], "suggestions": []}

    if _use_claude():
        try:
            result = _claude_json(
                "You help a volunteer organization understand anonymous registration responses. "
                "Be concise and practical. Never guess personal details about individuals.",
                f"Form: {form['title']}\nDescription: {form.get('description', '')[:500]}\n"
                f"Applications: {total}, by status: {json.dumps(by_status)}\n"
                f"Answer statistics: {json.dumps(question_stats)}\n"
                f"Shared interests: {json.dumps(interests)}\nShared skills: {json.dumps(skills)}\n"
                f"Free-text answers (anonymous):\n{json.dumps(text_answers)[:12000]}\n\n"
                "Write: an overview (2-3 sentences), the main preferences, notable highlights from the "
                "free-text answers, and 2-4 suggestions for the organizers.",
                {"type": "object", "additionalProperties": False,
                 "required": ["overview", "preferences", "highlights", "suggestions"],
                 "properties": {"overview": {"type": "string"},
                                "preferences": {"type": "array", "items": {"type": "string"}},
                                "highlights": {"type": "array", "items": {"type": "string"}},
                                "suggestions": {"type": "array", "items": {"type": "string"}}}},
            )
            monitoring.ai_request(True)
            return {**base, "provider": "claude", **result}
        except Exception as exc:
            log.warning("Claude summary failed, using local rules: %s", exc)
            monitoring.ai_request(False)

    preferences = []
    for q in question_stats:
        opts = q.get("options")
        if opts and q["answered"]:
            top = max(opts, key=lambda o: o["count"])
            tie = sum(1 for o in opts if o["count"] == top["count"]) > 1
            if top["count"] and not tie:
                pct = round(top["count"] / q["answered"] * 100)
                preferences.append(f"\"{top['label']}\" is the most common answer to \"{q['label']}\" ({pct}%).")
        elif q.get("number"):
            n = q["number"]
            preferences.append(f"\"{q['label']}\": average {n['avg']} (from {n['min']:g} to {n['max']:g}).")

    highlights = []
    for label, answers in text_answers.items():
        words = Counter(w for a in answers for w in set(_words(a)))
        common = [w for w, n in words.most_common(5) if n >= 2]
        if common:
            highlights.append(f"In \"{label}\", people often mention: {', '.join(common)}.")

    accepted = by_status.get("accepted", 0)
    pending = by_status.get("pending", 0)
    overview = (f"{total} volunteer{'s' if total != 1 else ''} applied to \"{form['title']}\". "
                f"{accepted} accepted, {pending} still waiting for review.")
    if interests:
        overview += f" The most shared interest is {interests[0]['label']}."
    suggestions = []
    if pending:
        suggestions.append(f"Review the {pending} pending application{'s' if pending != 1 else ''} so volunteers can plan.")
    if form.get("capacity") and accepted < form["capacity"]:
        suggestions.append(f"{form['capacity'] - accepted} spots are still free. Share the form in your groups.")
    if skills:
        suggestions.append(f"Many applicants know {skills[0]['label']}. Consider giving them matching tasks.")
    return {**base, "provider": "local", "overview": overview, "preferences": preferences,
            "highlights": highlights, "suggestions": suggestions}
