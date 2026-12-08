import json

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.database import get_db
from app.models import User
from app.schemas import LoginRequest, ProfileUpdateIn, UserOut
from app.services import profile
from app.services.auth import authenticate, login_session, logout_session, require_api_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

_ERROR = {
    "type": "object",
    "required": ["error", "message"],
    "properties": {"error": {"type": "string"}, "message": {"type": "string"}},
}
_VALIDATION_ERROR = {
    "type": "object",
    "required": ["error", "message", "details"],
    "properties": {
        "error": {"type": "string", "enum": ["VALIDATION_ERROR", "EMPTY_BODY"]},
        "message": {"type": "string"},
        "details": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["field", "code", "message"],
                "properties": {
                    "field": {"type": "string"},
                    "code": {"type": "string", "enum": ["INVALID_EMAIL"]},
                    "message": {"type": "string"},
                },
            },
        },
    },
}
_UNAUTHENTICATED = {"description": 'No valid session (`{"detail": "Not authenticated"}`).'}
_UNAVAILABLE = {
    "description": "Database unreachable (SERVICE_UNAVAILABLE).",
    "content": {"application/json": {"schema": _ERROR}},
}


@router.post("/login", response_model=UserOut)
def api_login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = authenticate(db, body.username, body.password)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
    login_session(request, user)
    return user


@router.post("/logout")
def api_logout(request: Request):
    logout_session(request)
    return {"status": "logged out"}


def _require_me(request: Request, db: Session) -> User:
    """The session user (never a client-supplied id). OperationalError propagates for a 503."""
    return require_api_user(request, db)


def _service_unavailable() -> JSONResponse:
    return JSONResponse(
        {
            "error": "SERVICE_UNAVAILABLE",
            "message": "The service is temporarily unavailable. Please try again later.",
        },
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


def _bad_request(error: str, message: str, details: list[dict] | None = None) -> JSONResponse:
    return JSONResponse(
        {"error": error, "message": message, "details": details or []},
        status_code=status.HTTP_400_BAD_REQUEST,
    )


@router.get(
    "/me",
    response_model=UserOut,
    responses={401: _UNAUTHENTICATED, 503: _UNAVAILABLE},
)
def api_me(request: Request, db: Session = Depends(get_db)):
    try:
        return _require_me(request, db)
    except OperationalError:
        return _service_unavailable()


@router.patch(
    "/me",
    response_model=UserOut,
    responses={
        400: {
            "description": "EMPTY_BODY, or VALIDATION_ERROR (unknown fields; INVALID_EMAIL in details).",
            "content": {"application/json": {"schema": _VALIDATION_ERROR}},
        },
        401: _UNAUTHENTICATED,
        409: {
            "description": "Email already used by another user (EMAIL_CONFLICT).",
            "content": {"application/json": {"schema": _ERROR}},
        },
        503: _UNAVAILABLE,
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": ProfileUpdateIn.model_json_schema()}},
        }
    },
)
async def api_update_me(request: Request, db: Session = Depends(get_db)):
    """Update the signed-in user's own email. The body is parsed here to return the a3 400 bodies."""
    try:
        user = await run_in_threadpool(_require_me, request, db)
    except OperationalError:
        return _service_unavailable()

    raw = await request.body()
    try:
        body = json.loads(raw) if raw.strip() else None
    except ValueError:
        body = None
    if not isinstance(body, dict) or not body:
        return _bad_request("EMPTY_BODY", "Request body must be a non-empty JSON object.")
    unknown = sorted(set(body) - set(ProfileUpdateIn.model_fields))
    if unknown:
        return _bad_request(
            "VALIDATION_ERROR", f"Unknown fields: {', '.join(unknown)}. Only email may be updated."
        )

    try:
        user = await run_in_threadpool(profile.update_email, db, user, body["email"])
    except profile.ProfileValidationError as e:
        return _bad_request(
            "VALIDATION_ERROR",
            "One or more fields failed validation.",
            [{"field": e.field, "code": e.code, "message": e.message}],
        )
    except profile.EmailConflictError as e:
        return JSONResponse(
            {"error": "EMAIL_CONFLICT", "message": e.message}, status_code=status.HTTP_409_CONFLICT
        )
    except OperationalError:
        return _service_unavailable()
    return user
