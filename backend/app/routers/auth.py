"""FR-01 register/login, FR-02 profile, FR-09 Telegram verification."""
from datetime import timedelta
from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session
from .. import monitoring, serializers as S, services
from ..config import settings
from ..database import get_db, utcnow
from ..deps import current_user
from ..errors import ApiError, conflict, success
from ..models import AuthSession, User
from ..schemas import DevVerifyIn, LoginIn, PasswordChange, ProfileUpdate, RegisterIn
from ..security import create_session, hash_password, hash_token, new_verify_code, verify_password
from ..telegram import bot_link

router = APIRouter(tags=["auth"])

def _verification_info(db: Session, user: User) -> dict:
    """Make sure the user has a fresh code and return how to verify."""
    if not user.verify_code or not user.verify_code_expires or user.verify_code_expires < utcnow():
        user.verify_code = new_verify_code()
        user.verify_code_expires = utcnow() + timedelta(minutes=settings.verify_code_minutes)
        db.commit()
    return {
        "code": user.verify_code,
        "expires_at": S.iso(user.verify_code_expires),
        "bot_username": settings.telegram_bot_username,
        "bot_link": bot_link(user.verify_code),
        "dev_mode": settings.dev_mode,
    }

@router.post("/auth/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.username.ilike(body.username))):
        raise conflict("This username is taken.")
    user = User(
        username=body.username,
        display_name=body.display_name,
        password_hash=hash_password(body.password),
        account_type=body.account_type,
        interests=[], skills=[],
    )
    db.add(user)
    db.commit()
    token = create_session(db, user)
    return success({"token": token, "user": S.me(user), "verification": _verification_info(db, user)},
                   "Account created. Verify it with our Telegram bot to continue.", status_code=201)

@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    if monitoring.login_locked(body.username):
        raise ApiError(429, "TOO_MANY_ATTEMPTS", "Too many failed attempts. Please wait 15 minutes and try again.")
    user = db.scalar(select(User).where(User.username.ilike(body.username)))
    if not user or not verify_password(body.password, user.password_hash):
        if monitoring.failed_login(body.username, user.id if user else None) and user:
            services.notify(db, user.id, "security", "Multiple failed login attempts",
                            "Someone tried to log in to your account 5 times. If it wasn't you, change your password.",
                            "/profile")
        raise ApiError(401, "INVALID_CREDENTIALS", "Wrong username or password.")
    if user.is_suspended:
        raise ApiError(403, "SUSPENDED", "This account is suspended. Contact the beav team.")
    monitoring.failed_logins.clear(body.username.lower())
    token = create_session(db, user)
    return success({"token": token, "user": S.me(user)}, "Logged in.")

@router.post("/auth/logout")
def logout(authorization: str = Header(), db: Session = Depends(get_db), _: User = Depends(current_user)):
    session = db.get(AuthSession, hash_token(authorization.split(" ", 1)[1].strip()))
    if session:
        db.delete(session)
        db.commit()
    return success(None, "Logged out.")

@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    return success(S.me(user))

@router.get("/auth/telegram")
def telegram_status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.is_verified:
        return success({"verified": True, "telegram_username": user.telegram_username})
    return success({"verified": False, **_verification_info(db, user)})

@router.post("/auth/telegram/dev-verify")
def dev_verify(body: DevVerifyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """DEV_MODE only: pretend the user sent /start <code> to the bot."""
    if not settings.dev_mode:
        raise ApiError(404, "NOT_FOUND", "This endpoint does not exist.")
    if user.is_verified:
        raise conflict("Your account is already verified.")
    info = _verification_info(db, user)
    verified = services.link_telegram(db, info["code"], body.telegram_id, body.telegram_username)
    return success(S.me(verified), "Telegram account linked (simulated).")

@router.patch("/me")
def update_profile(body: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(user, field, value)
    db.commit()
    return success(S.me(user), "Profile updated.")

@router.post("/me/password")
def change_password(body: PasswordChange, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise ApiError(400, "VALIDATION_ERROR", "Current password is wrong.",
                       [{"field": "current_password", "message": "Does not match"}])
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return success(None, "Password changed.")

@router.delete("/me")
def delete_account(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """FR-14: people can remove their data. Owners must hand over or delete their orgs first."""
    from ..models import Organization

    if db.scalar(select(Organization).where(Organization.owner_id == user.id)):
        raise conflict("Delete your organizations first (or ask us to transfer them).")
    db.delete(user)
    db.commit()
    return success(None, "Account deleted.")
