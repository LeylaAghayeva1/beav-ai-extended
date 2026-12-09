"""Notifications (FR-13), history (FR-10), reports, platform admin and health."""
from datetime import date
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from .. import serializers as S, services
from ..database import get_db
from ..deps import admin_user, verified_user
from ..errors import conflict, not_found, success
from ..models import (AuthSession, Form, Group, GroupMember, Notification, Organization, Report, SecurityEvent,
                      Submission, User)
from ..schemas import ReportIn
router = APIRouter()
@router.get("/health", tags=["health"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return success({"status": "ok", "database": "ok"})

@router.get("/notifications", tags=["notifications"])
def list_notifications(unread: bool = False, limit: int = Query(30, ge=1, le=100),
                       user: User = Depends(verified_user), db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread:
        stmt = stmt.where(Notification.read.is_(False))
    rows = db.scalars(stmt.order_by(Notification.id.desc()).limit(limit)).all()
    unread_count = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.read.is_(False)))
    return success([S.notification(n) for n in rows], meta={"unread": unread_count})

@router.post("/notifications/{notification_id}/read", tags=["notifications"])
def mark_read(notification_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise not_found("Notification")
    n.read = True
    db.commit()
    return success(S.notification(n))

@router.post("/notifications/read-all", tags=["notifications"])
def mark_all_read(user: User = Depends(verified_user), db: Session = Depends(get_db)):
    for n in db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read.is_(False))):
        n.read = True
    db.commit()
    return success(None, "All caught up.")

@router.get("/me/history", tags=["history"])
def history(user: User = Depends(verified_user), db: Session = Depends(get_db)):
    subs = db.scalars(select(Submission).where(Submission.volunteer_id == user.id)).all()
    today = date.today()
    accepted = [s for s in subs if s.status == "accepted"]
    past = [s for s in accepted if s.form.event_date and s.form.event_date < today]
    upcoming = [s for s in accepted if not s.form.event_date or s.form.event_date >= today]
    groups = db.scalar(select(func.count()).select_from(GroupMember).where(GroupMember.user_id == user.id))
    return success({
        "stats": {"applications": len([s for s in subs if s.status != "withdrawn"]),
                  "accepted": len(accepted), "events_attended": len(past), "groups": groups},
        "upcoming": [S.submission(s, with_form=True) for s in sorted(
            upcoming, key=lambda s: s.form.event_date or date.max)],
        "past": [S.submission(s, with_form=True) for s in sorted(
            past, key=lambda s: s.form.event_date, reverse=True)],
    })

@router.post("/reports", status_code=201, tags=["reports"])
def create_report(body: ReportIn, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    r = Report(reporter_id=user.id, **body.model_dump())
    db.add(r)
    db.commit()
    return success({"id": r.id}, "Thanks. The beav team will look at it.", status_code=201)

@router.get("/admin/overview", tags=["admin"])
def admin_overview(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where))

    return success({
        "users": count(User), "volunteers": count(User, User.account_type == "volunteer"),
        "organization_accounts": count(User, User.account_type == "organization"),
        "unverified": count(User, User.verified_at.is_(None)), "suspended": count(User, User.is_suspended.is_(True)),
        "organizations": count(Organization), "forms": count(Form), "applications": count(Submission),
        "groups": count(Group), "open_reports": count(Report, Report.status == "open"),
        "warnings": count(SecurityEvent, SecurityEvent.level != "INFO"),
    })

@router.get("/admin/events", tags=["admin"])
def admin_events(level: str = "", limit: int = Query(50, ge=1, le=200), _: User = Depends(admin_user),
                 db: Session = Depends(get_db)):
    stmt = select(SecurityEvent)
    if level:
        stmt = stmt.where(SecurityEvent.level == level.upper())
    rows = db.scalars(stmt.order_by(SecurityEvent.id.desc()).limit(limit)).all()
    return success([{"id": e.id, "level": e.level, "kind": e.kind, "message": e.message, "detail": e.detail,
                     "created_at": S.iso(e.created_at)} for e in rows])

@router.get("/admin/users", tags=["admin"])
def admin_users(q: str = "", _: User = Depends(admin_user), db: Session = Depends(get_db)):
    stmt = select(User)
    if q:
        stmt = stmt.where(User.username.ilike(f"%{q}%") | User.display_name.ilike(f"%{q}%"))
    rows = db.scalars(stmt.order_by(User.id.desc()).limit(100)).all()
    return success([{**S.public_user(u), "account_type": u.account_type, "is_verified": u.is_verified,
                     "is_suspended": u.is_suspended, "is_platform_admin": u.is_platform_admin,
                     "created_at": S.iso(u.created_at)} for u in rows])

@router.post("/admin/users/{user_id}/{action}", tags=["admin"])
def admin_suspend(user_id: int, action: str, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    if action not in ("suspend", "unsuspend"):
        raise not_found("Action")
    u = db.get(User, user_id)
    if not u:
        raise not_found("User")
    if u.id == me.id:
        raise conflict("You can't suspend yourself.")
    u.is_suspended = action == "suspend"
    if u.is_suspended: 
        for s in db.scalars(select(AuthSession).where(AuthSession.user_id == u.id)):
            db.delete(s)
    db.commit()
    from .. import monitoring

    monitoring.record_event("INFO", f"user_{action}", f"@{u.username} was {action}ed by @{me.username}.",
                            notify_team=False)
    return success({"id": u.id, "is_suspended": u.is_suspended}, f"User {action}ed.")

@router.get("/admin/reports", tags=["admin"])
def admin_reports(status: str = "open", _: User = Depends(admin_user), db: Session = Depends(get_db)):
    stmt = select(Report)
    if status:
        stmt = stmt.where(Report.status == status)
    rows = db.scalars(stmt.order_by(Report.id.desc()).limit(100)).all()
    return success([{"id": r.id, "reporter": S.public_user(r.reporter), "target_type": r.target_type,
                     "target_id": r.target_id, "reason": r.reason, "status": r.status,
                     "created_at": S.iso(r.created_at)} for r in rows])

@router.post("/admin/reports/{report_id}/resolve", tags=["admin"])
def resolve_report(report_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    r = db.get(Report, report_id)
    if not r:
        raise not_found("Report")
    r.status = "resolved"
    db.commit()
    services.notify(db, r.reporter_id, "report_resolved", "Your report was reviewed", "Thank you for helping.")
    return success({"id": r.id, "status": r.status}, "Report resolved.")