"""Turn database rows into JSON-friendly dicts.

Privacy (FR-14): `public_user` and `applicant` never include Telegram IDs or
password data. Only the account owner sees their own private fields.
"""
from datetime import datetime

from .config import settings
from .models import Form, Group, Message, Notification, Organization, Submission, User


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() + "Z" if dt else None


def me(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "account_type": user.account_type,
        "is_platform_admin": user.is_platform_admin,
        "is_verified": user.is_verified,
        "telegram_username": user.telegram_username,
        "bio": user.bio,
        "city": user.city,
        "interests": user.interests or [],
        "skills": user.skills or [],
        "created_at": iso(user.created_at),
    }


def public_user(user: User) -> dict:
    return {"id": user.id, "username": user.username, "display_name": user.display_name}


def applicant(user: User) -> dict:
    """What organizations may see about an applicant (only what helps them review)."""
    return {
        **public_user(user),
        "city": user.city,
        "bio": user.bio,
        "interests": user.interests or [],
        "skills": user.skills or [],
    }


def org(o: Organization, role: str | None = None) -> dict:
    data = {"id": o.id, "name": o.name, "description": o.description, "created_at": iso(o.created_at)}
    if role:
        data["my_role"] = role
    return data


def form(f: Form, taken: int | None = None, my_status: str | None = None, full: bool = True) -> dict:
    data = {
        "id": f.id,
        "org_id": f.org_id,
        "org_name": f.organization.name if f.organization else None,
        "title": f.title,
        "description": f.description,
        "location": f.location,
        "event_date": f.event_date.isoformat() if f.event_date else None,
        "capacity": f.capacity,
        "status": f.status,
        "tags": f.tags or [],
        "created_at": iso(f.created_at),
        "updated_at": iso(f.updated_at),
    }
    if full:
        data["questions"] = f.questions or []
    if taken is not None:
        data["taken"] = taken
        data["spots_left"] = max(f.capacity - taken, 0) if f.capacity else None
    if my_status is not None:
        data["my_status"] = my_status
    return data


def submission(s: Submission, with_form: bool = False, with_applicant: bool = False) -> dict:
    data = {
        "id": s.id,
        "form_id": s.form_id,
        "answers": s.answers or {},
        "status": s.status,
        "note": s.note,
        "created_at": iso(s.created_at),
        "updated_at": iso(s.updated_at),
    }
    if with_form:
        data["form"] = form(s.form, full=False)
    if with_applicant:
        data["applicant"] = applicant(s.volunteer)
    return data


def group(g: Group, members: int = 0, joined: bool | None = None) -> dict:
    data = {
        "id": g.id,
        "org_id": g.org_id,
        "org_name": g.organization.name if g.organization else None,
        "name": g.name,
        "description": g.description,
        "tags": g.tags or [],
        "members": members,
        "created_at": iso(g.created_at),
    }
    if joined is not None:
        data["joined"] = joined
    return data


def message(m: Message) -> dict:
    return {"id": m.id, "group_id": m.group_id, "author": public_user(m.user), "body": m.body,
            "created_at": iso(m.created_at)}


def notification(n: Notification) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link, "read": n.read,
            "created_at": iso(n.created_at)}


def invite_link(token: str) -> str:
    return f"{settings.frontend_url}/invite/{token}"
