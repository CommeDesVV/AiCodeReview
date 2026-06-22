"""Admin-only routes for user management and system overview."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_admin
from app.database import get_db
from app.db_models import User as DBUser
from app.models import UserOut

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _user_to_out(u: DBUser) -> UserOut:
    return UserOut(id=u.id, username=u.username, role=u.role, created_at=u.created_at)


@router.get("/users")
def admin_list_users(
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    """List all users."""
    users = db.query(DBUser).order_by(DBUser.created_at.desc()).all()
    return [_user_to_out(u) for u in users]


@router.put("/users/{user_id}/role")
def admin_update_role(
    user_id: str, body: dict,
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Change a user's role (admin/user)."""
    new_role = body.get("role", "")
    if new_role not in ("admin", "user"):
        raise HTTPException(400, "Role must be 'admin' or 'user'")

    user = db.query(DBUser).filter(DBUser.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    if user.id == current_user.id:
        raise HTTPException(400, "Cannot change your own role")

    user.role = new_role
    db.commit()
    return {"ok": True, "username": user.username, "role": user.role}


@router.delete("/users/{user_id}")
def admin_delete_user(
    user_id: str,
    current_user=Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Delete a user."""
    user = db.query(DBUser).filter(DBUser.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    if user.id == current_user.id:
        raise HTTPException(400, "Cannot delete yourself")

    # Unlink reviews before deleting
    from app.db_models import ReviewSession as DBReviewSession
    db.query(DBReviewSession).filter(DBReviewSession.user_id == user_id).update(
        {"user_id": None}
    )
    db.delete(user)
    db.commit()
    return {"ok": True, "message": f"User {user.username} deleted"}
