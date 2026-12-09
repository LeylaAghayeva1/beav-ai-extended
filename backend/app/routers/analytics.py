"""FR-06 analytics dashboard.

FR-14: everything here is aggregated (counts, percentages). No names, no
individual answers. Interests/skills only appear when 2+ applicants share them.
"""
from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import serializers as S
from ..database import get_db, utcnow
from ..deps import membership, verified_user
from ..errors import not_found, success
from ..models import Form, Group, GroupMember, Submission, User

router = APIRouter(tags=["analytics"])
MIN_GROUP_SIZE = 2


def shared_counts(values: list[list[str]], top: int = 8) -> list[dict]:
    c = Counter(v for vs in values for v in set(vs or []))
    return [{"label": k, "count": n} for k, n in c.most_common() if n >= MIN_GROUP_SIZE][:top]


def question_stats(questions: list[dict], answers: list[dict]) -> list[dict]:
    out = []
    for q in questions:
        values = [a.get(q["id"]) for a in answers if a.get(q["id"]) not in (None, "", [])]
        item = {"id": q["id"], "label": q["label"], "type": q["type"], "answered": len(values)}
        if q["type"] in ("single_choice", "multi_choice"):
            c = Counter()
            for v in values:
                c.update(v if isinstance(v, list) else [v])
            item["options"] = [{"label": o, "count": c.get(o, 0)} for o in q.get("options", [])]
        elif q["type"] == "yes_no":
            item["options"] = [{"label": "Yes", "count": sum(1 for v in values if v is True)},
                               {"label": "No", "count": sum(1 for v in values if v is False)}]
        elif q["type"] == "number":
            nums = [float(v) for v in values if isinstance(v, (int, float))]
            item["number"] = ({"min": min(nums), "max": max(nums), "avg": round(sum(nums) / len(nums), 1)}
                              if nums else None)
        out.append(item)
    return out


@router.get("/organizations/{org_id}/analytics")
def org_analytics(org_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    membership(db, org_id, user, "view_analytics")
    forms = db.scalars(select(Form).where(Form.org_id == org_id)).all()
    form_ids = [f.id for f in forms]
    subs = db.scalars(select(Submission).where(Submission.form_id.in_(form_ids or [-1]))).all()
    live = [s for s in subs if s.status != "withdrawn"]

    by_status = Counter(s.status for s in subs)
    since = utcnow() - timedelta(days=29)
    daily = Counter(s.created_at.date().isoformat() for s in subs if s.created_at >= since)
    days = [(since + timedelta(days=i)).date().isoformat() for i in range(30)]

    groups = db.scalars(select(Group).where(Group.org_id == org_id)).all()
    gm = dict(db.execute(select(GroupMember.group_id, func.count()).where(
        GroupMember.group_id.in_([g.id for g in groups] or [-1])).group_by(GroupMember.group_id)).all())

    per_form = []
    for f in forms:
        fs = [s for s in live if s.form_id == f.id]
        accepted = sum(1 for s in fs if s.status == "accepted")
        per_form.append({
            "id": f.id, "title": f.title, "status": f.status, "applications": len(fs), "accepted": accepted,
            "capacity": f.capacity,
            "fill_rate": round(accepted / f.capacity * 100) if f.capacity else None,
        })
    per_form.sort(key=lambda r: -r["applications"])

    applicants = {s.volunteer_id: s.volunteer for s in live}
    decided = by_status.get("accepted", 0) + by_status.get("rejected", 0)
    return success({
        "totals": {
            "forms": len(forms),
            "published_forms": sum(1 for f in forms if f.status == "published"),
            "applications": len(live),
            "unique_volunteers": len(applicants),
            "accepted": by_status.get("accepted", 0),
            "acceptance_rate": round(by_status.get("accepted", 0) / decided * 100) if decided else None,
            "groups": len(groups),
            "group_members": sum(gm.values()),
        },
        "forms_by_status": dict(Counter(f.status for f in forms)),
        "applications_by_status": dict(by_status),
        "applications_per_day": [{"date": d, "count": daily.get(d, 0)} for d in days],
        "per_form": per_form,
        "groups": [{"id": g.id, "name": g.name, "members": gm.get(g.id, 0)} for g in groups],
        "top_interests": shared_counts([u.interests for u in applicants.values()]),
        "top_skills": shared_counts([u.skills for u in applicants.values()]),
    })


@router.get("/forms/{form_id}/analytics")
def form_analytics(form_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    f = db.get(Form, form_id)
    if not f:
        raise not_found("Form")
    membership(db, f.org_id, user, "view_analytics")
    subs = db.scalars(select(Submission).where(Submission.form_id == f.id,
                                               Submission.status != "withdrawn")).all()
    return success({
        "form": S.form(f, full=False),
        "applications": len(subs),
        "by_status": dict(Counter(s.status for s in subs)),
        "questions": question_stats(f.questions or [], [s.answers or {} for s in subs]),
        "top_interests": shared_counts([s.volunteer.interests for s in subs]),
        "top_skills": shared_counts([s.volunteer.skills for s in subs]),
    })
