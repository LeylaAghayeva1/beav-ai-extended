"""Organization workspaces, members, roles and invitations (FR-15)."""
from datetime import timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from .. import serializers as S, services
from ..config import settings
from ..database import get_db, utcnow
from ..deps import current_user, membership, verified_user
from ..errors import conflict, forbidden, not_found, success
from ..models import Invitation, Membership, Organization, User
from ..schemas import InviteCreate, OrgCreate, OrgUpdate, RoleChange
from ..security import new_invite_token
from ..telegram import bot_link
router = APIRouter(tags=["organizations"])
def _org_payload(db: Session, org: Organization, m: Membership) -> dict:
    return {**S.org(org, m.role), "permissions": services.permissions_for(m.role),
            "members": len(org.memberships)}
@router.get("/organizations")
def my_organizations(user: User = Depends(verified_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Membership).where(Membership.user_id == user.id)).all()
    return success([_org_payload(db, m.organization, m) for m in rows])
@router.post("/organizations", status_code=201)
def create_organization(body: OrgCreate, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    if user.account_type != "organization":
        raise forbidden("Only organization accounts can create organizations.")
    org = Organization(name=body.name, description=body.description, owner_id=user.id)
    db.add(org)
    db.flush()
    m = Membership(org_id=org.id, user_id=user.id, role="owner")
    db.add(m)
    db.commit()
    db.refresh(org)
    return success(_org_payload(db, org, m), "Organization created.", status_code=201)
@router.get("/organizations/{org_id}")
def get_organization(org_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    m = membership(db, org_id, user)
    return success(_org_payload(db, m.organization, m))
@router.put("/organizations/{org_id}")
def update_organization(org_id: int, body: OrgUpdate, user: User = Depends(verified_user),
                        db: Session = Depends(get_db)):
    m = membership(db, org_id, user, "manage_org")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(m.organization, k, v)
    db.commit()
    return success(_org_payload(db, m.organization, m), "Organization updated.")
@router.delete("/organizations/{org_id}")
def delete_organization(org_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    m = membership(db, org_id, user, "manage_org")
    db.delete(m.organization)
    db.commit()
    return success(None, "Organization deleted.")
@router.get("/organizations/{org_id}/members")
def list_members(org_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    membership(db, org_id, user)
    rows = db.scalars(select(Membership).where(Membership.org_id == org_id).order_by(Membership.joined_at)).all()
    return success([{**S.public_user(r.user), "membership_id": r.id, "role": r.role,
                     "joined_at": S.iso(r.joined_at)} for r in rows])
@router.patch("/organizations/{org_id}/members/{membership_id}")
def change_role(org_id: int, membership_id: int, body: RoleChange, user: User = Depends(verified_user),
                db: Session = Depends(get_db)):
    membership(db, org_id, user, "invite")
    target = db.get(Membership, membership_id)
    if not target or target.org_id != org_id:
        raise not_found("Member")
    if target.role == "owner":
        raise forbidden("The owner's role cannot be changed.")
    target.role = body.role
    db.commit()
    services.notify(db, target.user_id, "role_changed", f"Your role in {target.organization.name} is now {body.role}",
                    link=f"/org/{org_id}")
    return success({"membership_id": target.id, "role": target.role}, "Role updated.")
@router.delete("/organizations/{org_id}/members/{membership_id}")
def remove_member(org_id: int, membership_id: int, user: User = Depends(verified_user),
                  db: Session = Depends(get_db)):
    me = membership(db, org_id, user)
    target = db.get(Membership, membership_id)
    if not target or target.org_id != org_id:
        raise not_found("Member")
    if target.role == "owner":
        raise forbidden("The owner cannot be removed.")
    if target.user_id != user.id and me.role != "owner":
        raise forbidden("Only the owner can remove other members.")
    db.delete(target)
    db.commit()
    return success(None, "Member removed." if target.user_id != user.id else "You left the organization.")
def _invite_payload(inv: Invitation) -> dict:
    return {
        "id": inv.id, "role": inv.role, "status": inv.status,
        "link": S.invite_link(inv.token),
        "telegram_link": bot_link(f"inv_{inv.token}"),
        "created_at": S.iso(inv.created_at), "expires_at": S.iso(inv.expires_at),
    }
@router.get("/organizations/{org_id}/invitations")
def list_invitations(org_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    membership(db, org_id, user, "invite")
    rows = db.scalars(select(Invitation).where(Invitation.org_id == org_id)
                      .order_by(Invitation.created_at.desc())).all()
    return success([_invite_payload(i) for i in rows])
@router.post("/organizations/{org_id}/invitations", status_code=201)
def create_invitation(org_id: int, body: InviteCreate, user: User = Depends(verified_user),
                      db: Session = Depends(get_db)):
    membership(db, org_id, user, "invite")
    inv = Invitation(org_id=org_id, token=new_invite_token(), role=body.role, created_by=user.id,
                     expires_at=utcnow() + timedelta(days=settings.invitation_days))
    db.add(inv)
    db.commit()
    return success(_invite_payload(inv), "Invitation link created. Share it with the person you want to invite.", status_code=201)
@router.delete("/organizations/{org_id}/invitations/{invitation_id}")
def revoke_invitation(org_id: int, invitation_id: int, user: User = Depends(verified_user),
                      db: Session = Depends(get_db)):
    membership(db, org_id, user, "invite")
    inv = db.get(Invitation, invitation_id)
    if not inv or inv.org_id != org_id:
        raise not_found("Invitation")
    if inv.status != "pending":
        raise conflict(f"This invitation is already {inv.status}.")
    inv.status = "revoked"
    db.commit()
    return success(_invite_payload(inv), "Invitation revoked.")
@router.get("/invitations/{token}")
def view_invitation(token: str, db: Session = Depends(get_db)):
    """Public: shows which organization and role the link is for (no private data)."""
    inv = services.get_valid_invitation(db, token)
    return success({"organization": {"id": inv.org_id, "name": inv.organization.name,
                                     "description": inv.organization.description},
                    "role": inv.role, "expires_at": S.iso(inv.expires_at),
                    "telegram_link": bot_link(f"inv_{token}")})
@router.post("/invitations/{token}/accept")
def accept(token: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    org = services.accept_invitation(db, token, user)
    return success({"org_id": org.id, "name": org.name}, f"Welcome to {org.name}!")
@router.post("/invitations/{token}/decline")
def decline(token: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    services.decline_invitation(db, token, user)
    return success(None, "Invitation declined.")