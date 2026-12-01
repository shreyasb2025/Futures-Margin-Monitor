"""Password hashing, session lookup and role checks."""

from functools import lru_cache

from fastapi import Depends, HTTPException, Request, status
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User

TRADER = "trader"
RISK_MANAGER = "risk_manager"
SESSION_KEY = "user_id"

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


@lru_cache(maxsize=32)
def hash_password(password: str) -> str:
    # Cached so reseeding (tests, demo resets) doesn't re-run bcrypt every time.
    return _pwd.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _pwd.verify(password, password_hash)
    except ValueError:
        return False


def authenticate(db: Session, username: str, password: str) -> User | None:
    user = db.query(User).filter(User.username == username).one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        return None
    return user


def login_session(request: Request, user: User) -> None:
    request.session.clear()
    request.session[SESSION_KEY] = user.id


def logout_session(request: Request) -> None:
    request.session.clear()


def current_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get(SESSION_KEY)
    if user_id is None:
        return None
    return db.get(User, user_id)


# ---- API dependencies (401 / 403) ----


def require_api_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = current_user(request, db)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


def require_risk_manager(user: User = Depends(require_api_user)) -> User:
    if user.role != RISK_MANAGER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Risk manager role required")
    return user


def can_view_account(user: User, account_id: int) -> bool:
    return user.role == RISK_MANAGER or user.account_id == account_id


def can_trade_account(user: User, account_id: int) -> bool:
    return user.role == TRADER and user.account_id == account_id


def check_view_account(user: User, account_id: int) -> None:
    if not can_view_account(user, account_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No access to this account")


def check_trade_account(user: User, account_id: int) -> None:
    if not can_trade_account(user, account_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed to trade this account")


# ---- Page dependency (redirect to /login) ----


class LoginRequired(Exception):
    """Raised by page routes; turned into a redirect to /login in main.py."""


def require_page_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = current_user(request, db)
    if user is None:
        raise LoginRequired()
    return user
