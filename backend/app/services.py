"""Business logic shared by the HTTP routes and the Telegram bot."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import monitoring, telegram
from .database import utcnow
from .errors import ApiError, conflict
from .models import Invitation, Membership, Notification, Organization, User

ROLE_PERMISSIONS = {
    "owner": {"manage_org", "invite", "manage_forms", "review", "manage_groups", "view_analytics"},
    "manager": {"manage_forms", "review", "manage_groups", "view_analytics"},
    "reviewer": {"review", "view_analytics"},
}
INVITABLE_ROLES = ("manager", "reviewer")

def permissions_for(role: str) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role, set()))

def user_by_telegram(db: Session, telegram_id: str) -> User | None:
    return db.scalar(select(User).where(User.telegram_id == str(telegram_id)))

def link_telegram(db: Session, code: str, telegram_id: str, telegram_username: str | None) -> User:
    """Link a Telegram account to the beav account that owns `code` (FR-09)."""
    code = (code or "").strip().upper()
    user = db.scalar(select(User).where(User.verify_code == code))
    if not user or not user.verify_code_expires or user.verify_code_expires < utcnow():
        raise ApiError(400, "INVALID_CODE", "This verification code is invalid or expired. Get a new one on beav.")
    owner = user_by_telegram(db, telegram_id)
    if owner and owner.id != user.id:
        monitoring.duplicate_registration(telegram_id)
        raise conflict("This Telegram account is already linked to another beav account.", "DUPLICATE_TELEGRAM")
    user.telegram_id = str(telegram_id)
    user.telegram_username = telegram_username
    user.verified_at = utcnow()
    user.verify_code = None
    user.verify_code_expires = None
    db.commit()
    monitoring.record_event("INFO", "account_verified", f"Account @{user.username} verified via Telegram.",
                            notify_team=False)
    return user

def notify(db: Session, user_id: int, kind: str, title: str, body: str = "", link: str = "",
           commit: bool = True) -> None:
    db.add(Notification(user_id=user_id, kind=kind, title=title, body=body, link=link))
    if commit:
        db.commit()
    user = db.get(User, user_id)
    if user and user.telegram_id:
        from .config import settings

        text = f"beav: {title}" + (f"\n{body}" if body else "") + (f"\n{settings.frontend_url}{link}" if link else "")
        telegram.send_async(user.telegram_id, text)

def get_valid_invitation(db: Session, token: str) -> Invitation:
    inv = db.scalar(select(Invitation).where(Invitation.token == token))
    if not inv:
        monitoring.invalid_invitation("unknown token")
        raise ApiError(404, "INVALID_INVITATION", "This invitation link is not valid.")
    if inv.status != "pending":
        monitoring.invalid_invitation(f"status={inv.status}")
        raise ApiError(410, "INVALID_INVITATION", f"This invitation was already {inv.status}.")
    if inv.expires_at < utcnow():
        monitoring.invalid_invitation("expired")
        raise ApiError(410, "INVALID_INVITATION", "This invitation has expired. Ask the owner for a new link.")
    return inv

def accept_invitation(db: Session, token: str, user: User) -> Organization:
    inv = get_valid_invitation(db, token)
    if not user.is_verified:
        raise ApiError(403, "NOT_VERIFIED", "Verify your Telegram account before accepting the invitation.")
    if user.account_type != "organization":
        raise ApiError(400, "WRONG_ACCOUNT_TYPE",
                       "Invitations are for organization accounts. Register an organization account to join.")
    exists = db.scalar(select(Membership).where(Membership.org_id == inv.org_id, Membership.user_id == user.id))
    if exists:
        raise conflict("You are already a member of this organization.")
    db.add(Membership(org_id=inv.org_id, user_id=user.id, role=inv.role))
    inv.status = "accepted"
    inv.used_by = user.id
    db.commit()
    if inv.created_by:
        notify(db, inv.created_by, "member_joined", f"{user.display_name} joined {inv.organization.name}",
               f"Role: {inv.role}", f"/org/{inv.org_id}/members")
    return inv.organization

def decline_invitation(db: Session, token: str, user: User | None) -> None:
    inv = get_valid_invitation(db, token)
    inv.status = "declined"
    inv.used_by = user.id if user else None
    db.commit()
    if inv.created_by:
        notify(db, inv.created_by, "invite_declined", "An invitation was declined",
               f"{inv.organization.name} · role {inv.role}", f"/org/{inv.org_id}/members")