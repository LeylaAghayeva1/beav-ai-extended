"""Reusable checks: who is calling, are they verified, what may they do."""
from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session
from .auth import TOKENS as DEMO_TOKENS, invalid_token, read_bearer
from .config import settings
from .database import get_db, utcnow
from .errors import ApiError, forbidden, not_found
from .models import AuthSession, Membership, User
from .security import hash_token
from .services import ROLE_PERMISSIONS

def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    token = read_bearer(authorization)
    user = None
    if settings.dev_mode and token in DEMO_TOKENS:
        user = db.scalar(select(User).where(User.username == DEMO_TOKENS[token]))
    else:
        session = db.get(AuthSession, hash_token(token))
        if session and session.expires_at >= utcnow():
            user = db.get(User, session.user_id)
    if not user:
        raise invalid_token()
    if user.is_suspended:
        raise ApiError(403, "SUSPENDED", "This account is suspended. Contact the beav team.")
    return user

def verified_user(user: User = Depends(current_user)) -> User:
    """FR-09: features are locked until the Telegram account is verified."""
    if not user.is_verified and not user.is_platform_admin:
        raise ApiError(403, "NOT_VERIFIED", "Verify your account with our Telegram bot first.")
    return user

def volunteer_user(user: User = Depends(verified_user)) -> User:
    if user.account_type != "volunteer":
        raise forbidden("Only volunteer accounts can do this.")
    return user

def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_platform_admin:
        raise not_found("Page")
    return user

def membership(db: Session, org_id: int, user: User, permission: str | None = None) -> Membership:
    """Return the caller's membership in an organization.

    Not a member -> 404 (we don't reveal that the org's private data exists, FR-14).
    Member without the needed permission -> 403.
    """
    m = db.scalar(select(Membership).where(Membership.org_id == org_id, Membership.user_id == user.id))
    if not m:
        raise not_found("Organization")
    if permission and permission not in ROLE_PERMISSIONS.get(m.role, set()):
        raise forbidden(f"Your role ({m.role}) does not allow this.")
    return m