"""Workspace CRUD and membership endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_user,
    get_workspace_membership,
    require_owner,
)
from app.core.database import get_db
from app.models.auth import User, Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.auth import MemberAdd, MemberOut, WorkspaceCreate, WorkspaceOut
from app.schemas.common import OkResponse
from app.services.audit import record_audit

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


def _workspace_out(ws: Workspace, member: WorkspaceMember) -> WorkspaceOut:
    return WorkspaceOut(
        id=ws.id,
        name=ws.name,
        description=ws.description,
        created_by=ws.created_by,
        created_at=ws.created_at,
        role=member.role.value if hasattr(member.role, "value") else str(member.role),
    )


@router.get("", response_model=list[WorkspaceOut])
def list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Workspace, WorkspaceMember)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .filter(WorkspaceMember.user_id == user.id)
        .order_by(Workspace.created_at.desc())
        .all()
    )
    return [_workspace_out(ws, member) for ws, member in rows]


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = Workspace(name=payload.name.strip(), description=payload.description, created_by=user.id)
    db.add(ws)
    db.flush()
    member = WorkspaceMember(workspace_id=ws.id, user_id=user.id, role=WorkspaceRole.owner)
    db.add(member)
    record_audit(
        db,
        action="workspace.create",
        user_id=user.id,
        workspace_id=ws.id,
        resource_type="workspace",
        resource_id=str(ws.id),
        ip_address=request.client.host if request.client else "",
    )
    db.commit()
    db.refresh(ws)
    db.refresh(member)
    return _workspace_out(ws, member)


@router.get("/{workspace_id}", response_model=WorkspaceOut)
def get_workspace(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        # workspace deleted (stale membership rows may still exist)
        raise HTTPException(status_code=404, detail="Workspace not found")
    return _workspace_out(ws, member)


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
def update_workspace(
    workspace_id: int,
    payload: WorkspaceCreate,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    require_owner(member)
    ws = db.get(Workspace, workspace_id)
    ws.name = payload.name.strip()
    ws.description = payload.description
    db.commit()
    db.refresh(ws)
    return _workspace_out(ws, member)


@router.delete("/{workspace_id}", response_model=OkResponse)
def delete_workspace(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    require_owner(member)
    db.query(Workspace).filter(Workspace.id == workspace_id).delete()
    db.commit()
    return OkResponse(message="Workspace deleted")


@router.get("/{workspace_id}/members", response_model=list[MemberOut])
def list_members(
    workspace_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .filter(WorkspaceMember.workspace_id == workspace_id)
        .all()
    )
    return [
        MemberOut(
            id=m.id,
            user_id=m.user_id,
            email=u.email,
            full_name=u.full_name,
            role=m.role.value if hasattr(m.role, "value") else str(m.role),
            created_at=m.created_at,
        )
        for m, u in rows
    ]


@router.post("/{workspace_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def add_member(
    workspace_id: int,
    payload: MemberAdd,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    require_owner(member)
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No user with that email")
    existing = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user.id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already a member")
    new_member = WorkspaceMember(
        workspace_id=workspace_id,
        user_id=user.id,
        role=WorkspaceRole(payload.role),
    )
    db.add(new_member)
    record_audit(
        db,
        action="workspace.member_add",
        user_id=member.user_id,
        workspace_id=workspace_id,
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()
    db.refresh(new_member)
    return MemberOut(
        id=new_member.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=payload.role,
        created_at=new_member.created_at,
    )


@router.delete("/{workspace_id}/members/{user_id}", response_model=OkResponse)
def remove_member(
    workspace_id: int,
    user_id: int,
    member: WorkspaceMember = Depends(get_workspace_membership),
    db: Session = Depends(get_db),
):
    if member.role != WorkspaceRole.owner and member.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner role required")
    target = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id)
        .first()
    )
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found")
    if target.role == WorkspaceRole.owner:
        owners = (
            db.query(WorkspaceMember)
            .filter(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.role == WorkspaceRole.owner,
            )
            .count()
        )
        if owners <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove the last owner",
            )
    db.delete(target)
    db.commit()
    return OkResponse(message="Member removed")
