"""FR-03 forms, FR-04 browse + apply, FR-05 review applications, FR-10 history."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import monitoring, serializers as S, services
from ..database import get_db
from ..deps import admin_user, membership, verified_user, volunteer_user
from ..errors import ApiError, bad_request, conflict, not_found, success
from ..models import Form, Membership, Organization, Submission, User
from ..schemas import FormCreate, FormStatus, FormUpdate, SubmissionIn, SubmissionReview

router = APIRouter(tags=["forms"])

ACTIVE = ("pending", "accepted")


def taken_counts(db: Session, form_ids: list[int]) -> dict[int, int]:
    if not form_ids:
        return {}
    rows = db.execute(select(Submission.form_id, func.count()).where(
        Submission.form_id.in_(form_ids), Submission.status.in_(ACTIVE)).group_by(Submission.form_id)).all()
    return dict(rows)


def _is_member(db: Session, org_id: int, user: User) -> bool:
    return db.scalar(select(Membership.id).where(Membership.org_id == org_id, Membership.user_id == user.id)) is not None


def _form_missing(form_id) -> ApiError:
    return ApiError(404, "NOT_FOUND", f"Form with id '{form_id}' was not found.")


def _get_form(db: Session, form_id: int) -> Form:
    f = db.get(Form, form_id)
    if not f:
        raise _form_missing(form_id)
    return f


def _manageable_form(db: Session, form_id: int, user: User, permission: str = "manage_forms") -> Form:
    """A form the caller may manage, or 404.

    Prototype rule: the platform admin can manage every form; everyone else only
    their own (in beav: forms of organizations they belong to, with the right role).
    """
    f = _get_form(db, form_id)
    if user.is_platform_admin:
        return f
    if not _is_member(db, f.org_id, user):
        raise _form_missing(form_id)
    membership(db, f.org_id, user, permission)
    return f


def _check_title_is_unique(db: Session, title: str, org_id: int, exclude_id: int | None = None) -> None:
    """Stop with 409 if this organization already has a form with the same title.

    From the prototype (forms_service._check_title_is_unique): the comparison
    ignores capital letters, so "Beach Cleanup" and "beach cleanup" count as the
    same title. exclude_id skips the form being updated, so saving a form
    without changing its title still works.
    """
    stmt = select(Form.id).where(Form.org_id == org_id, func.lower(Form.title) == title.lower())
    if exclude_id is not None:
        stmt = stmt.where(Form.id != exclude_id)
    if db.scalar(stmt) is not None:
        raise ApiError(409, "CONFLICT", f"A form titled '{title}' already exists for this organization.")


def _notify_applicants(db: Session, f: Form, kind: str, title: str, body: str = "") -> None:
    rows = db.scalars(select(Submission).where(Submission.form_id == f.id,
                                               Submission.status != "withdrawn")).all()
    for s in rows:
        services.notify(db, s.volunteer_id, kind, title, body, f"/forms/{f.id}", commit=False)
    db.commit()


def _set_status(db: Session, f: Form, new: str) -> None:
    """Change draft/published/closed and tell applicants (FR-13)."""
    old = f.status
    if new == old:
        return
    if new == "published" and not f.questions:
        raise bad_request("Add at least one question before publishing.")
    f.status = new
    db.commit()
    if new == "closed" and old == "published":
        _notify_applicants(db, f, "form_closed", f"Registration for \"{f.title}\" is closed")
    elif new == "published" and old == "closed":
        _notify_applicants(db, f, "form_reopened", f"\"{f.title}\" is open again")


def _page_meta(total: int, page: int, per_page: int) -> dict:
    return {"total": total, "page": page, "perPage": per_page, "pages": max((total + per_page - 1) // per_page, 1)}


@router.get("/forms")
def browse_forms(
    q: str = "", tag: str = "", org_id: int | None = None,
    page: int = Query(1, ge=1, description="Page number, starts at 1"),
    perPage: int = Query(12, ge=1, le=100, description="Forms per page (1-100)"),
    user: User = Depends(verified_user), db: Session = Depends(get_db),
):
    """Published forms that volunteers can apply to."""
    stmt = select(Form).where(Form.status == "published")
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Form.title.ilike(like), Form.description.ilike(like), Form.location.ilike(like)))
    if org_id:
        stmt = stmt.where(Form.org_id == org_id)
    rows = db.scalars(stmt.order_by(Form.event_date.is_(None), Form.event_date, Form.id.desc())).all()
    if tag:
        rows = [f for f in rows if tag.lower() in (f.tags or [])]
    total = len(rows)
    rows = rows[(page - 1) * perPage: page * perPage]
    taken = taken_counts(db, [f.id for f in rows])
    mine = dict(db.execute(select(Submission.form_id, Submission.status).where(
        Submission.volunteer_id == user.id, Submission.form_id.in_([f.id for f in rows]))).all())
    data = [S.form(f, taken.get(f.id, 0), mine.get(f.id, ""), full=False) for f in rows]
    return success(data, f"{total} form(s) found.", meta=_page_meta(total, page, perPage))


@router.get("/forms/tags")
def popular_tags(user: User = Depends(verified_user), db: Session = Depends(get_db)):
    counts: dict[str, int] = {}
    for tags in db.scalars(select(Form.tags).where(Form.status == "published")):
        for t in tags or []:
            counts[t] = counts.get(t, 0) + 1
    return success([t for t, _ in sorted(counts.items(), key=lambda x: (-x[1], x[0]))][:20])


@router.get("/forms/{form_id}")
def get_form(form_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    """Published and closed forms are public to logged-in users; drafts only to their organization."""
    f = _get_form(db, form_id)
    member = _is_member(db, f.org_id, user)
    if f.status == "draft" and not (member or user.is_platform_admin):
        raise _form_missing(form_id)
    mine = db.scalar(select(Submission).where(Submission.form_id == f.id, Submission.volunteer_id == user.id))
    data = S.form(f, taken_counts(db, [f.id]).get(f.id, 0), mine.status if mine else "")
    data["my_submission"] = S.submission(mine) if mine else None
    data["can_manage"] = member
    return success(data, "Form retrieved successfully.")


def _list_with_counts(db: Session, rows: list[Form], page: int, per_page: int):
    total = len(rows)
    rows = rows[(page - 1) * per_page: page * per_page]
    taken = taken_counts(db, [f.id for f in rows])
    counts = dict(db.execute(select(Submission.form_id, func.count()).where(
        Submission.form_id.in_([f.id for f in rows] or [-1]), Submission.status != "withdrawn")
        .group_by(Submission.form_id)).all())
    data = [{**S.form(f, taken.get(f.id, 0), full=False), "submissions": counts.get(f.id, 0)} for f in rows]
    return success(data, f"{total} form(s) found.", meta=_page_meta(total, page, per_page))


@router.get("/organizations/{org_id}/forms")
def org_forms(
    org_id: int,
    page: int = Query(1, ge=1, description="Page number, starts at 1"),
    perPage: int = Query(50, ge=1, le=100, description="Forms per page (1-100)"),
    status: FormStatus | None = Query(None, description="Filter: draft, published or closed"),
    user: User = Depends(verified_user), db: Session = Depends(get_db),
):
    """All forms of one organization (prototype's "list my forms"), with pagination and status filter."""
    if not user.is_platform_admin:
        membership(db, org_id, user)
    stmt = select(Form).where(Form.org_id == org_id)
    if status:
        stmt = stmt.where(Form.status == status)
    return _list_with_counts(db, db.scalars(stmt.order_by(Form.updated_at.desc())).all(), page, perPage)


@router.get("/admin/forms")
def admin_all_forms(
    page: int = Query(1, ge=1, description="Page number, starts at 1"),
    perPage: int = Query(10, ge=1, le=100, description="Forms per page (1-100)"),
    status: FormStatus | None = Query(None, description="Filter: draft, published or closed"),
    user: User = Depends(admin_user), db: Session = Depends(get_db),
):
    """Prototype's admin view: every form on the platform."""
    stmt = select(Form)
    if status:
        stmt = stmt.where(Form.status == status)
    return _list_with_counts(db, db.scalars(stmt.order_by(Form.id)).all(), page, perPage)


@router.post("/organizations/{org_id}/forms", status_code=201)
def create_form(org_id: int, body: FormCreate, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    if not user.is_platform_admin:
        membership(db, org_id, user, "manage_forms")
    elif db.get(Organization, org_id) is None:
        raise not_found("Organization")
    _check_title_is_unique(db, body.title, org_id)
    f = Form(org_id=org_id, created_by=user.id, status=body.status or "draft", **body.fields())
    if f.status == "published" and not f.questions:
        raise bad_request("Add at least one question before publishing.")
    db.add(f)
    db.commit()
    db.refresh(f)
    msg = "Form created successfully." if f.status != "draft" else "Form saved as draft."
    return success(S.form(f, 0), msg, status_code=201)


@router.put("/forms/{form_id}")
def update_form(form_id: int, body: FormUpdate, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    f = _manageable_form(db, form_id, user)
    if f.status == "closed" and body.status in (None, "closed"):
        raise conflict("Closed forms can't be edited. Reopen it first.")
    _check_title_is_unique(db, body.title, f.org_id, exclude_id=f.id)
    old_ids = {q["id"] for q in f.questions or []}
    was_published = f.status == "published"
    for k, v in body.fields().items():
        setattr(f, k, v)
    db.commit()
    if body.status:
        _set_status(db, f, body.status)
    if was_published and f.status == "published":
        changed_questions = old_ids != {q["id"] for q in f.questions}
        _notify_applicants(db, f, "form_updated", f"\"{f.title}\" was updated",
                           "The questions changed, please review your answers." if changed_questions
                           else "Check the new details (date, place or description).")
    return success(S.form(f, taken_counts(db, [f.id]).get(f.id, 0)), "Form updated successfully.")


@router.post("/forms/{form_id}/publish")
def publish_form(form_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    f = _manageable_form(db, form_id, user)
    if f.status == "published":
        raise conflict("This form is already published.")
    _set_status(db, f, "published")
    return success(S.form(f, taken_counts(db, [f.id]).get(f.id, 0)), "Form published. Volunteers can see it now.")


@router.post("/forms/{form_id}/close")
def close_form(form_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    f = _manageable_form(db, form_id, user)
    if f.status != "published":
        raise conflict("Only published forms can be closed.")
    _set_status(db, f, "closed")
    return success(S.form(f, taken_counts(db, [f.id]).get(f.id, 0)), "Form closed.")


@router.delete("/forms/{form_id}")
def delete_form(form_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    f = _manageable_form(db, form_id, user)
    has_apps = db.scalar(select(func.count()).select_from(Submission).where(Submission.form_id == f.id))
    if has_apps:
        raise conflict("This form already has applications. Close it instead of deleting.")
    db.delete(f)
    db.commit()
    return success(None, "Form deleted successfully.")


def _validate_answers(questions: list[dict], answers: dict) -> tuple[dict, list[dict]]:
    errors, clean = [], {}
    known = {q["id"] for q in questions}
    for key in answers:
        if key not in known:
            errors.append({"field": f"answers.{key}", "message": "Unknown question"})
    for q in questions:
        qid, value = q["id"], answers.get(q["id"])
        empty = value is None or value == "" or value == []
        if empty:
            if q.get("required"):
                errors.append({"field": f"answers.{qid}", "message": f"\"{q['label']}\" is required"})
            continue
        t = q["type"]
        ok = True
        if t in ("short_text", "long_text"):
            ok = isinstance(value, str) and len(value) <= (200 if t == "short_text" else 3000)
            value = value.strip() if ok else value
        elif t == "number":
            ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        elif t == "yes_no":
            ok = isinstance(value, bool)
        elif t == "single_choice":
            ok = isinstance(value, str) and value in q.get("options", [])
        elif t == "multi_choice":
            ok = isinstance(value, list) and all(v in q.get("options", []) for v in value)
        if not ok:
            errors.append({"field": f"answers.{qid}", "message": f"Invalid answer for \"{q['label']}\""})
        else:
            clean[qid] = value
    return clean, errors


@router.post("/forms/{form_id}/submissions", status_code=201)
def apply(form_id: int, body: SubmissionIn, user: User = Depends(volunteer_user), db: Session = Depends(get_db)):
    f = db.get(Form, form_id)
    if not f or f.status == "draft":
        monitoring.submission_failed("form not found")
        raise not_found("Form")
    if f.status != "published":
        monitoring.submission_failed("form closed")
        raise conflict("Registration for this form is closed.", "FORM_CLOSED")
    existing = db.scalar(select(Submission).where(Submission.form_id == f.id, Submission.volunteer_id == user.id))
    if existing and existing.status != "withdrawn":
        raise conflict("You already applied to this form.", "ALREADY_APPLIED")
    answers, errors = _validate_answers(f.questions or [], body.answers)
    if errors:
        monitoring.submission_failed("validation")
        raise bad_request("Please check your answers.", errors)
    taken = taken_counts(db, [f.id]).get(f.id, 0)
    status = "waitlisted" if f.capacity and taken >= f.capacity else "pending"
    if existing:  # re-applying after withdrawing
        existing.answers, existing.status, existing.note = answers, status, ""
        sub = existing
    else:
        sub = Submission(form_id=f.id, volunteer_id=user.id, answers=answers, status=status)
        db.add(sub)
    db.commit()
    msg = ("The form is full, so you're on the waitlist. We'll let you know if a spot opens."
           if status == "waitlisted" else "Application sent! You'll get a notification when it's reviewed.")
    return success(S.submission(sub), msg, status_code=201)


@router.get("/me/submissions")
def my_submissions(user: User = Depends(verified_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Submission).where(Submission.volunteer_id == user.id)
                      .order_by(Submission.created_at.desc())).all()
    return success([S.submission(s, with_form=True) for s in rows])


@router.put("/submissions/{submission_id}")
def edit_my_submission(submission_id: int, body: SubmissionIn, user: User = Depends(volunteer_user),
                       db: Session = Depends(get_db)):
    s = db.get(Submission, submission_id)
    if not s or s.volunteer_id != user.id:
        raise not_found("Application")
    if s.form.status != "published" or s.status in ("withdrawn", "rejected"):
        raise conflict("This application can't be edited anymore.")
    answers, errors = _validate_answers(s.form.questions or [], body.answers)
    if errors:
        monitoring.submission_failed("validation")
        raise bad_request("Please check your answers.", errors)
    s.answers = answers
    db.commit()
    return success(S.submission(s), "Answers updated.")


@router.post("/submissions/{submission_id}/withdraw")
def withdraw(submission_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    s = db.get(Submission, submission_id)
    if not s or s.volunteer_id != user.id:
        raise not_found("Application")
    if s.status == "withdrawn":
        raise conflict("Already withdrawn.")
    s.status = "withdrawn"
    db.commit()
    return success(S.submission(s), "Application withdrawn.")

@router.get("/forms/{form_id}/submissions")
def list_submissions(form_id: int, status: str = "", user: User = Depends(verified_user),
                     db: Session = Depends(get_db)):
    f = _get_form(db, form_id)
    membership(db, f.org_id, user, "review")
    stmt = select(Submission).where(Submission.form_id == f.id)
    if status:
        stmt = stmt.where(Submission.status == status)
    rows = db.scalars(stmt.order_by(Submission.created_at)).all()
    return success([S.submission(s, with_applicant=True) for s in rows],
                   meta={"form": S.form(f, taken_counts(db, [f.id]).get(f.id, 0))})


@router.patch("/submissions/{submission_id}")
def review(submission_id: int, body: SubmissionReview, user: User = Depends(verified_user),
           db: Session = Depends(get_db)):
    s = db.get(Submission, submission_id)
    if not s:
        raise not_found("Application")
    membership(db, s.form.org_id, user, "review")
    if s.status == "withdrawn":
        raise conflict("The volunteer withdrew this application.")
    if body.status == "accepted" and s.status != "accepted" and s.form.capacity:
        if taken_counts(db, [s.form_id]).get(s.form_id, 0) - (1 if s.status == "pending" else 0) >= s.form.capacity:
            raise conflict("The form is at full capacity. Free a spot first.", "FORM_FULL")
    changed = s.status != body.status
    s.status, s.note = body.status, body.note
    db.commit()
    if changed:
        words = {"accepted": "accepted 🎉", "waitlisted": "waitlisted", "rejected": "not accepted this time",
                 "pending": "back in review"}
        services.notify(db, s.volunteer_id, "application_status",
                        f"Your application to \"{s.form.title}\" was {words[body.status]}",
                        body.note, f"/forms/{s.form_id}")
    return success(S.submission(s, with_applicant=True), "Application updated.")
