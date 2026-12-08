"""The signed-in user's own profile (email), shared by the API and the pages."""

import re

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import User

MAX_EMAIL_LENGTH = 254  # RFC 5321 path limit (a3)
MAX_LOCAL_PART_LENGTH = 64

# Dot-atom local part without quote characters, "@", then at least two dot-separated
# domain labels (letters, digits, inner hyphens). No whitespace, quotes, "<" or ">".
_ATOM = r"[A-Za-z0-9!#$%&*+/=?^_{|}~-]+"
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_EMAIL_RE = re.compile(rf"(?P<local>{_ATOM}(?:\.{_ATOM})*)@{_LABEL}(?:\.{_LABEL})+")

INVALID_EMAIL_MESSAGE = "Invalid email address. Use the form name@example.org, at most 254 characters."


class ProfileValidationError(ValueError):
    def __init__(self, message: str = INVALID_EMAIL_MESSAGE):
        super().__init__(message)
        self.field = "email"
        self.code = "INVALID_EMAIL"
        self.message = message


class EmailConflictError(Exception):
    def __init__(self, message: str = "This email address is already used by another user."):
        super().__init__(message)
        self.message = message


def normalize_email(value: object) -> str | None:
    """None clears the email; a string is stripped and must be a well-formed address."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ProfileValidationError("Email must be a string or null.")
    email = value.strip()
    if not 1 <= len(email) <= MAX_EMAIL_LENGTH:
        raise ProfileValidationError()
    match = _EMAIL_RE.fullmatch(email)
    if match is None or len(match.group("local")) > MAX_LOCAL_PART_LENGTH:
        raise ProfileValidationError()
    return email


def update_email(db: Session, user: User, value: object) -> User:
    """Set the given (session) user's email. OperationalError propagates to the caller."""
    email = normalize_email(value)
    user.email = email
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise EmailConflictError() from exc
    db.refresh(user)
    return user
