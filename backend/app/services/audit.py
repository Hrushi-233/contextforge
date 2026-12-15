"""Audit log writer (security events)."""
from sqlalchemy.orm import Session

from app.models.auth import AuditLog


def record_audit(
    db: Session,
    *,
    action: str,
    user_id: int | None = None,
    workspace_id: int | None = None,
    resource_type: str = "",
    resource_id: str = "",
    ip_address: str = "",
    details: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            workspace_id=workspace_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id != "" else "",
            ip_address=ip_address,
            details=details,
        )
    )
