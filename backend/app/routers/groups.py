"""FR-07 organizations manage groups, FR-08 volunteers discover, join and chat."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from .. import serializers as S, services
from ..database import get_db
from ..deps import membership, verified_user
from ..errors import conflict, not_found, success
from ..models import Group, GroupMember, Membership, Message, Notification, User
from ..schemas import GroupCreate, MessageIn
router = APIRouter(tags=["groups"])
def member_counts(db: Session, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    return dict(db.execute(select(GroupMember.group_id, func.count()).where(GroupMember.group_id.in_(ids))
                           .group_by(GroupMember.group_id)).all())

def _joined_ids(db: Session, user: User) -> set[int]:
    return set(db.scalars(select(GroupMember.group_id).where(GroupMember.user_id == user.id)))

def _get_group(db: Session, group_id: int) -> Group:
    g = db.get(Group, group_id)
    if not g:
        raise not_found("Group")
    return g

def _access(db: Session, g: Group, user: User) -> tuple[bool, bool]:
    """(is group member, is org member)"""
    joined = db.scalar(select(GroupMember.id).where(GroupMember.group_id == g.id,
                                                    GroupMember.user_id == user.id)) is not None
    staff = db.scalar(select(Membership.id).where(Membership.org_id == g.org_id,
                                                  Membership.user_id == user.id)) is not None
    return joined, staff

@router.get("/groups")
def discover(q: str = "", joined: bool = False, page: int = Query(1, ge=1), perPage: int = Query(20, ge=1, le=100),
             user: User = Depends(verified_user), db: Session = Depends(get_db)):
    stmt = select(Group)
    mine = _joined_ids(db, user)
    if joined:
        stmt = stmt.where(Group.id.in_(mine or {-1}))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Group.name.ilike(like), Group.description.ilike(like)))
    rows = db.scalars(stmt.order_by(Group.created_at.desc())).all()
    total = len(rows)
    rows = rows[(page - 1) * perPage: page * perPage]
    counts = member_counts(db, [g.id for g in rows])
    return success([S.group(g, counts.get(g.id, 0), g.id in mine) for g in rows],
                   meta={"total": total, "page": page, "perPage": perPage})

@router.get("/groups/{group_id}")
def get_group(group_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    g = _get_group(db, group_id)
    joined, staff = _access(db, g, user)
    data = S.group(g, member_counts(db, [g.id]).get(g.id, 0), joined)
    data["can_manage"] = staff
    data["can_chat"] = joined or staff
    return success(data)

@router.get("/organizations/{org_id}/groups")
def org_groups(org_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    membership(db, org_id, user)
    rows = db.scalars(select(Group).where(Group.org_id == org_id).order_by(Group.created_at.desc())).all()
    counts = member_counts(db, [g.id for g in rows])
    return success([S.group(g, counts.get(g.id, 0)) for g in rows])

@router.post("/organizations/{org_id}/groups", status_code=201)
def create_group(org_id: int, body: GroupCreate, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    membership(db, org_id, user, "manage_groups")
    g = Group(org_id=org_id, **body.model_dump())
    db.add(g)
    db.commit()
    db.refresh(g)
    return success(S.group(g, 0), "Group created.", status_code=201)

@router.put("/groups/{group_id}")
def update_group(group_id: int, body: GroupCreate, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    g = _get_group(db, group_id)
    membership(db, g.org_id, user, "manage_groups")
    for k, v in body.model_dump().items():
        setattr(g, k, v)
    db.commit()
    return success(S.group(g, member_counts(db, [g.id]).get(g.id, 0)), "Group updated.")

@router.delete("/groups/{group_id}")
def delete_group(group_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    g = _get_group(db, group_id)
    membership(db, g.org_id, user, "manage_groups")
    db.delete(g)
    db.commit()
    return success(None, "Group deleted.")

@router.post("/groups/{group_id}/join")
def join(group_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    g = _get_group(db, group_id)
    joined, _ = _access(db, g, user)
    if joined:
        raise conflict("You are already in this group.")
    db.add(GroupMember(group_id=g.id, user_id=user.id))
    db.commit()
    return success(S.group(g, member_counts(db, [g.id]).get(g.id, 0), True), f"You joined {g.name}.")

@router.post("/groups/{group_id}/leave")
def leave(group_id: int, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    g = _get_group(db, group_id)
    gm = db.scalar(select(GroupMember).where(GroupMember.group_id == g.id, GroupMember.user_id == user.id))
    if not gm:
        raise conflict("You are not in this group.")
    db.delete(gm)
    db.commit()
    return success(S.group(g, member_counts(db, [g.id]).get(g.id, 0), False), f"You left {g.name}.")

@router.get("/groups/{group_id}/messages")
def messages(group_id: int, after_id: int = 0, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    g = _get_group(db, group_id)
    joined, staff = _access(db, g, user)
    if not (joined or staff):
        raise not_found("Group chat")
    rows = db.scalars(select(Message).where(Message.group_id == g.id, Message.id > after_id)
                      .order_by(Message.id.desc()).limit(100)).all()
    return success([S.message(m) for m in reversed(rows)])

@router.post("/groups/{group_id}/messages", status_code=201)
def post_message(group_id: int, body: MessageIn, user: User = Depends(verified_user), db: Session = Depends(get_db)):
    g = _get_group(db, group_id)
    joined, staff = _access(db, g, user)
    if not (joined or staff):
        raise not_found("Group chat")
    m = Message(group_id=g.id, user_id=user.id, body=body.body.strip())
    db.add(m)
    db.commit()
    link = f"/groups/{g.id}"
    recipients = db.scalars(select(GroupMember.user_id).where(GroupMember.group_id == g.id,
                                                              GroupMember.user_id != user.id)).all()
    pending = set(db.scalars(select(Notification.user_id).where(
        Notification.link == link, Notification.read.is_(False), Notification.user_id.in_(recipients or [-1]))))
    for uid in recipients:
        if uid not in pending:
            services.notify(db, uid, "group_activity", f"New messages in {g.name}",
                            f"{user.display_name}: {m.body[:80]}", link, commit=False)
    db.commit()
    return success(S.message(m), "Sent.", status_code=201)

@router.get("/me/groups")
def my_groups(user: User = Depends(verified_user), db: Session = Depends(get_db)):
    ids = _joined_ids(db, user)
    rows = db.scalars(select(Group).where(Group.id.in_(ids or {-1}))).all()
    counts = member_counts(db, [g.id for g in rows])
    return success([S.group(g, counts.get(g.id, 0), True) for g in rows])