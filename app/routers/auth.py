from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import LoginRequest, UserOut
from app.services.auth import authenticate, login_session, logout_session, require_api_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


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


@router.get("/me", response_model=UserOut)
def api_me(user: User = Depends(require_api_user)):
    return user
