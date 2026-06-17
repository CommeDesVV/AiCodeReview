"""Simple API Key authentication.

Single-user mode: validates Bearer token from Authorization header.
Used as a FastAPI dependency instead of middleware (avoids CORS conflicts).
"""

from fastapi import Header, HTTPException

from app.config import settings


async def verify_token(authorization: str = Header("")) -> None:
    """FastAPI dependency: check Bearer token on every protected route."""
    if not settings.auth_token:
        return  # Auth disabled

    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid Authorization header")

    token = authorization.removeprefix("Bearer ").strip()
    if token != settings.auth_token:
        raise HTTPException(401, "Invalid auth token")
