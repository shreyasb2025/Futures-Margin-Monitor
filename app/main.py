import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.database import SessionLocal, init_db
from app.routers import accounts, auth, contracts, pages
from app.seed import backfill_seed_emails, seed_if_empty
from app.services.auth import LoginRequired

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_: FastAPI):
    added = init_db()
    with SessionLocal() as db:
        seed_if_empty(db)
        if added:  # only on the start that upgrades an older database (ADR-1)
            backfill_seed_emails(db)
    yield


app = FastAPI(title="Futures Position & Margin Monitor", version="1.0.0", lifespan=lifespan)

_session_secret = os.getenv("SESSION_SECRET")
if not _session_secret:
    raise RuntimeError("SESSION_SECRET must be set in the environment; see README 'Run'.")

app.add_middleware(
    SessionMiddleware,
    secret_key=_session_secret,
    session_cookie="mm_session",
    same_site="lax",
    https_only=False,
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.exception_handler(LoginRequired)
async def login_required_handler(request: Request, _: LoginRequired):
    # HTMX requests need a header-driven redirect instead of a swapped-in login page.
    if request.headers.get("HX-Request"):
        return Response(status_code=status.HTTP_200_OK, headers={"HX-Redirect": "/login"})
    return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(accounts.router)
app.include_router(contracts.router)
app.include_router(pages.router)
