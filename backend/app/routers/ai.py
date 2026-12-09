"""FR-11 recommendations and FR-12 AI summary + PDF export."""
from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ai, monitoring, pdf_report, serializers as S
from ..database import get_db
from ..deps import membership, verified_user
from ..errors import ApiError, not_found, success
from ..models import AiSummary, Form, Group, GroupMember, Organization, Submission, User
from ..schemas import FormDraftRequest
from .analytics import question_stats, shared_counts
from .forms import taken_counts
from .groups import member_counts

router = APIRouter(tags=["ai"])


@router.get("/me/recommendations")
def recommendations(user: User = Depends(verified_user), db: Session = Depends(get_db)):
    applied = set(db.scalars(select(Submission.form_id).where(Submission.volunteer_id == user.id)))
    joined = set(db.scalars(select(GroupMember.group_id).where(GroupMember.user_id == user.id)))
    forms = [f for f in db.scalars(select(Form).where(Form.status == "published")) if f.id not in applied]
    groups = [g for g in db.scalars(select(Group)) if g.id not in joined]
    taken = taken_counts(db, [f.id for f in forms])
    counts = member_counts(db, [g.id for g in groups])
    result = ai.recommend(
        S.me(user),
        [S.form(f, taken.get(f.id, 0), full=False) for f in forms],
        [S.group(g, counts.get(g.id, 0)) for g in groups],
    )
    return success(result["items"], meta={"provider": result["provider"]})


@router.post("/organizations/{org_id}/forms/ai-draft")
def ai_form_draft(org_id: int, body: FormDraftRequest, user: User = Depends(verified_user),
                  db: Session = Depends(get_db)):
    """AI form builder: answers to a short questionnaire in, a DRAFT form out.

    Nothing is saved. The caller edits the draft and saves it with the normal
    POST /organizations/{org_id}/forms. Same permission as creating a form.
    """
    if not user.is_platform_admin:
        membership(db, org_id, user, "manage_forms")
    elif db.get(Organization, org_id) is None:
        raise not_found("Organization")
    if not monitoring.allow_ai_draft(user.id):
        raise ApiError(429, "TOO_MANY_ATTEMPTS", "Too many AI drafts this hour. Please try again later.")
    result = ai.draft_form(body.model_dump())
    return success(result, "Draft created. Review it before saving; nothing has been saved yet.")


def _form_for_staff(db: Session, form_id: int, user: User) -> Form:
    f = db.get(Form, form_id)
    if not f:
        raise not_found("Form")
    membership(db, f.org_id, user, "view_analytics")
    return f


@router.post("/forms/{form_id}/ai-summary", status_code=201)
def create_summary(form_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    f = _form_for_staff(db, form_id, user)
    subs = db.scalars(select(Submission).where(Submission.form_id == f.id)).all()
    live = [s for s in subs if s.status != "withdrawn"]
    by_status: dict[str, int] = {}
    for s in live:
        by_status[s.status] = by_status.get(s.status, 0) + 1
    text_qs = [q for q in f.questions or [] if q["type"] in ("short_text", "long_text")]
    text_answers = {q["label"]: [s.answers[q["id"]] for s in live if s.answers.get(q["id"])] for q in text_qs}
    content = ai.summarize(
        S.form(f, full=False),
        question_stats(f.questions or [], [s.answers or {} for s in live]),
        {k: v for k, v in text_answers.items() if v},
        shared_counts([s.volunteer.interests for s in live]),
        shared_counts([s.volunteer.skills for s in live]),
        by_status,
    )
    row = AiSummary(form_id=f.id, provider=content["provider"], content=content)
    db.add(row)
    db.commit()
    return success({**content, "id": row.id, "created_at": S.iso(row.created_at)}, "Summary ready.", status_code=201)


def _latest(db: Session, form_id: int) -> AiSummary | None:
    return db.scalar(select(AiSummary).where(AiSummary.form_id == form_id).order_by(AiSummary.id.desc()))


@router.get("/forms/{form_id}/ai-summary")
def latest_summary(form_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    _form_for_staff(db, form_id, user)
    row = _latest(db, form_id)
    return success({**row.content, "id": row.id, "created_at": S.iso(row.created_at)} if row else None)


@router.get("/forms/{form_id}/ai-summary.pdf")
def summary_pdf(form_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    f = _form_for_staff(db, form_id, user)
    row = _latest(db, form_id)
    if not row:
        raise not_found("Summary (generate one first)")
    data = pdf_report.build(row.content, f.organization.name, S.iso(row.created_at))
    safe = "".join(c if c.isalnum() else "-" for c in f.title.lower()).strip("-")[:40] or "form"
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="beav-summary-{safe}.pdf"'})
