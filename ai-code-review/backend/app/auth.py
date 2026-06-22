"""JWT-based authentication with user roles.

Provides FastAPI dependencies:
  - get_current_user: requires valid JWT, returns User ORM
  - require_admin: requires current user to have admin role

When settings.auth_token is empty, auth is disabled (backward compatible).
"""

from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header, HTTPException
from jose import JWTError, jwt
import bcrypt
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.db_models import User

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def create_access_token(data: dict) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.auth_token or "dev-secret", algorithm=ALGORITHM)


def get_current_user(
    authorization: str = Header(""),
    db: Session = Depends(get_db),
) -> User | None:
    """FastAPI dependency: validate JWT and return the current user.

    Returns None if auth is disabled (settings.auth_token is empty)
    for backward compatibility with single-user mode.
    """
    if not settings.auth_token:
        return None

    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid Authorization header")

    token = authorization.removeprefix("Bearer ").strip()
    try:
        payload = jwt.decode(token, settings.auth_token, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(401, "Invalid token")
    except JWTError:
        raise HTTPException(401, "Invalid or expired token")

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(401, "User not found")
    return user


def require_admin(current_user: User | None = Depends(get_current_user)) -> User | None:
    """FastAPI dependency: require admin role."""
    if current_user is not None and current_user.role != "admin":
        raise HTTPException(403, "Admin access required")
    return current_user
