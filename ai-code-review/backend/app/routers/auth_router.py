from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.config import settings
from app.database import get_db
from app.db_models import User as DBUser
from app.models import Token, UserLogin, UserOut, UserRegister

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _user_to_out(u: DBUser) -> UserOut:
    return UserOut(id=u.id, username=u.username, role=u.role, created_at=u.created_at)


@router.post("/register", response_model=Token)
def register(req: UserRegister, db: Session = Depends(get_db)):
    """Register a new user. Returns JWT token."""
    if not settings.auth_token:
        raise HTTPException(400, "Registration is disabled when auth is off")

    existing = db.query(DBUser).filter(DBUser.username == req.username).first()
    if existing:
        raise HTTPException(409, "Username already exists")

    # First registered user becomes admin automatically
    is_first = db.query(DBUser).count() == 0
    user = DBUser(
        username=req.username,
        hashed_password=hash_password(req.password),
        role="admin" if is_first else "user",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token({"sub": user.id, "role": user.role})
    return Token(access_token=token)


@router.post("/login", response_model=Token)
def login(req: UserLogin, db: Session = Depends(get_db)):
    """Authenticate and return JWT token."""
    if not settings.auth_token:
        raise HTTPException(400, "Auth is disabled (set AUTH_TOKEN in .env)")

    user = db.query(DBUser).filter(DBUser.username == req.username).first()
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(401, "Invalid username or password")

    token = create_access_token({"sub": user.id, "role": user.role})
    return Token(access_token=token)


@router.get("/me", response_model=UserOut)
def me(current_user: DBUser = Depends(get_current_user)):
    """Return current user info."""
    if not settings.auth_token:
        # Auth is disabled — tell the frontend to skip login
        raise HTTPException(418, "auth_disabled")
    if not current_user:
        raise HTTPException(401, "Not authenticated")
    return _user_to_out(current_user)
