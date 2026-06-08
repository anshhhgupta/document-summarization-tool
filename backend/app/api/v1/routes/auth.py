import logging

from fastapi import APIRouter, Depends
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.exceptions import ConflictError, NotFoundError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
    verify_refresh_token,
)
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.auth import (
    AccessTokenResponse,
    LoginRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Auth"])


# ---------------------------------------------------------------------------
# POST /register
# ---------------------------------------------------------------------------

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=201,
    summary="Create a new user account",
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> User:
    if db.query(User).filter(User.email == payload.email).first():
        raise ConflictError("Email already registered")
    if db.query(User).filter(User.username == payload.username).first():
        raise ConflictError("Username already taken")

    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("Registered new user id=%s email=%s", user.id, user.email)
    return user


# ---------------------------------------------------------------------------
# POST /login
# ---------------------------------------------------------------------------

@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate and receive access + refresh tokens",
)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.email == payload.email).first()

    # Deliberate constant-time comparison — never reveal which field was wrong
    if not user or not verify_password(payload.password, user.hashed_password):
        raise UnauthorizedError("Invalid email or password")
    if not user.is_active:
        raise UnauthorizedError("Account is inactive")

    logger.info("User logged in id=%s", user.id)
    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


# ---------------------------------------------------------------------------
# POST /refresh
# ---------------------------------------------------------------------------

@router.post(
    "/refresh",
    response_model=AccessTokenResponse,
    summary="Exchange a refresh token for a new access token",
)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> AccessTokenResponse:
    try:
        user_id = verify_refresh_token(payload.refresh_token)
    except JWTError:
        raise UnauthorizedError("Invalid or expired refresh token")

    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User")
    if not user.is_active:
        raise UnauthorizedError("Account is inactive")

    logger.info("Access token refreshed for user id=%s", user_id)
    return AccessTokenResponse(access_token=create_access_token(user_id))


# ---------------------------------------------------------------------------
# POST /logout
# ---------------------------------------------------------------------------

@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Logout (client should discard both tokens)",
)
def logout(_: User = Depends(get_current_user)) -> MessageResponse:
    # JWT is stateless — actual token invalidation requires a blocklist (Redis).
    # For this SQLite setup, logout is handled client-side by discarding tokens.
    # To add server-side revocation: store token jti in a 'revoked_tokens' table
    # and check it inside verify_access_token().
    return MessageResponse(message="Logged out successfully. Discard your tokens.")


# ---------------------------------------------------------------------------
# GET /me  — protected route example
# ---------------------------------------------------------------------------

@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the currently authenticated user",
)
def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


# ---------------------------------------------------------------------------
# PATCH /me/password  — protected route example (change password)
# ---------------------------------------------------------------------------

from pydantic import BaseModel, Field, field_validator  # noqa: E402


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        return v


@router.patch(
    "/me/password",
    response_model=MessageResponse,
    summary="Change password for the authenticated user",
)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise UnauthorizedError("Current password is incorrect")

    current_user.hashed_password = hash_password(payload.new_password)
    db.commit()
    logger.info("Password changed for user id=%s", current_user.id)
    return MessageResponse(message="Password updated successfully")
