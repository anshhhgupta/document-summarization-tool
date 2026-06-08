from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, UnauthorizedError
from app.core.security import verify_access_token
from app.db.models.user import User
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Validates Bearer JWT and returns the authenticated User.
    Raises HTTP 401 for any auth failure.
    """
    if credentials is None:
        raise UnauthorizedError("Bearer token missing")

    try:
        user_id = verify_access_token(credentials.credentials)
    except JWTError:
        raise UnauthorizedError("Invalid or expired token")

    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User", user_id)
    if not user.is_active:
        raise UnauthorizedError("Account is inactive")

    return user


def get_current_active_user(user: User = Depends(get_current_user)) -> User:
    """Alias kept for explicitness in route signatures."""
    return user
