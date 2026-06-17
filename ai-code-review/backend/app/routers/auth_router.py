from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.config import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    token: str


class LoginResponse(BaseModel):
    ok: bool
    message: str


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest):
    """Validate auth token. Returns 200 if valid, 401 otherwise."""
    if not settings.auth_token:
        return LoginResponse(ok=True, message="Auth disabled")
    if req.token == settings.auth_token:
        return LoginResponse(ok=True, message="Authenticated")
    raise HTTPException(401, "Invalid token")
