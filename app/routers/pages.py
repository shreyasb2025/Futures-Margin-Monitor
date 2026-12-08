from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Account, User
from app.seed import reset_database
from app.services import portfolio, profile
from app.services.auth import (
    RISK_MANAGER,
    authenticate,
    can_trade_account,
    current_user,
    login_session,
    logout_session,
    require_page_user,
)

templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _money(value) -> str:
    if value is None:
        return "n/a"
    v = Decimal(value)
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v):,.2f}"


def _price(value, grouping: bool = True) -> str:
    v = Decimal(value).normalize()
    # Show at least 2 decimals, more when the price needs them (e.g. ZN 110.375).
    exp = -v.as_tuple().exponent if v.as_tuple().exponent < 0 else 0
    sep = "," if grouping else ""
    return f"{v:{sep}.{max(2, exp)}f}"


def _pnl_class(value) -> str:
    if value is None:
        return ""
    v = Decimal(value)
    return "profit" if v > 0 else "loss" if v < 0 else ""


templates.env.filters["money"] = _money
templates.env.filters["price"] = _price
templates.env.filters["pnl_class"] = _pnl_class

router = APIRouter(include_in_schema=False)


def resolve_account(db: Session, user: User, account_id: int | None) -> Account:
    """Traders always get their own account; risk managers may pick any."""
    if user.role == RISK_MANAGER:
        if account_id is None:
            accounts = portfolio.list_accounts(db)
            if not accounts:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "No accounts")
            return accounts[0]
        return portfolio.get_account_or_404(db, account_id)
    if account_id is not None and account_id != user.account_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No access to this account")
    return portfolio.get_account_or_404(db, user.account_id)


def _base_ctx(request: Request, db: Session, user: User, account: Account | None = None) -> dict:
    ctx = {"request": request, "user": user, "account": account}
    if user.role == RISK_MANAGER:
        ctx["accounts"] = portfolio.list_accounts(db)
    return ctx


# ---------- login ----------


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    if current_user(request, db) is not None:
        return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(request, "login.html", {"error": None, "username": ""})


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    db: Session = Depends(get_db),
):
    user = authenticate(db, username, password)
    if user is None:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "Invalid username or password.", "username": username},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    login_session(request, user)
    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/logout")
def logout(request: Request):
    logout_session(request)
    return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)


# ---------- dashboard ----------


def _dashboard_ctx(request, db, user, account_id):
    account = resolve_account(db, user, account_id)
    ctx = _base_ctx(request, db, user, account)
    ctx["summary"] = portfolio.account_summary(db, account)
    return ctx


@router.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    account_id: int | None = None,
    user: User = Depends(require_page_user),
    db: Session = Depends(get_db),
):
    return templates.TemplateResponse(
        request, "dashboard.html", _dashboard_ctx(request, db, user, account_id)
    )


@router.get("/partials/dashboard", response_class=HTMLResponse)
def dashboard_partial(
    request: Request,
    account_id: int | None = None,
    user: User = Depends(require_page_user),
    db: Session = Depends(get_db),
):
    return templates.TemplateResponse(
        request, "_dashboard_body.html", _dashboard_ctx(request, db, user, account_id)
    )


# ---------- trades ----------


def _trades_ctx(request, db, user, account, symbol=None, errors=None, form=None):
    ctx = _base_ctx(request, db, user, account)
    ctx.update(
        summary=portfolio.account_summary(db, account),
        trades=portfolio.list_trades(db, account.id, symbol),
        contracts=portfolio.list_contracts(db),
        symbol=(symbol or "").upper(),
        can_trade=can_trade_account(user, account.id),
        errors=errors or {},
        form=form or {"symbol": "", "side": "BUY", "quantity": "", "price": ""},
        message=None,
    )
    return ctx


@router.get("/trades", response_class=HTMLResponse)
def trades_page(
    request: Request,
    account_id: int | None = None,
    symbol: str | None = None,
    user: User = Depends(require_page_user),
    db: Session = Depends(get_db),
):
    account = resolve_account(db, user, account_id)
    return templates.TemplateResponse(
        request, "trades.html", _trades_ctx(request, db, user, account, symbol)
    )


@router.get("/partials/trades", response_class=HTMLResponse)
def trades_partial(
    request: Request,
    account_id: int | None = None,
    symbol: str | None = None,
    user: User = Depends(require_page_user),
    db: Session = Depends(get_db),
):
    account = resolve_account(db, user, account_id)
    return templates.TemplateResponse(
        request, "_trades_workspace.html", _trades_ctx(request, db, user, account, symbol)
    )


@router.post("/trades", response_class=HTMLResponse)
def trades_submit(
    request: Request,
    symbol: str = Form(""),
    side: str = Form(""),
    quantity: str = Form(""),
    price: str = Form(""),
    filter_symbol: str = Form(""),
    user: User = Depends(require_page_user),
    db: Session = Depends(get_db),
):
    account = resolve_account(db, user, user.account_id)
    if not can_trade_account(user, account.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed to trade")
    form = {"symbol": symbol, "side": side, "quantity": quantity, "price": price}
    try:
        trade = portfolio.add_trade(db, account, symbol, side, quantity, price)
    except portfolio.TradeValidationError as e:
        ctx = _trades_ctx(request, db, user, account, filter_symbol, errors=e.errors, form=form)
        return templates.TemplateResponse(
            request, "_trades_workspace.html", ctx, status_code=status.HTTP_200_OK
        )
    ctx = _trades_ctx(request, db, user, account, filter_symbol)
    ctx["message"] = f"Added {trade.side} {trade.quantity} {trade.symbol} @ {_price(trade.price)}"
    ctx["form"]["symbol"] = trade.symbol
    return templates.TemplateResponse(request, "_trades_workspace.html", ctx)


# ---------- prices ----------


@router.get("/prices", response_class=HTMLResponse)
def prices_page(
    request: Request,
    user: User = Depends(require_page_user),
    db: Session = Depends(get_db),
):
    ctx = _base_ctx(request, db, user)
    ctx["contracts"] = portfolio.list_contracts(db)
    ctx["can_edit"] = user.role == RISK_MANAGER
    return templates.TemplateResponse(request, "prices.html", ctx)


@router.post("/prices/{symbol}", response_class=HTMLResponse)
def prices_submit(
    request: Request,
    symbol: str,
    price: str = Form(""),
    user: User = Depends(require_page_user),
    db: Session = Depends(get_db),
):
    if user.role != RISK_MANAGER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Risk manager role required")
    error = None
    saved = False
    try:
        contract = portfolio.set_price(db, symbol, price)
        saved = True
    except portfolio.TradeValidationError as e:
        error = e.errors["price"]
        contract = portfolio.contracts_by_symbol(db).get(symbol.upper())
    return templates.TemplateResponse(
        request,
        "_price_row.html",
        {"c": contract, "can_edit": True, "error": error, "saved": saved, "value": price},
    )


@router.post("/admin/reset")
def reset_page(user: User = Depends(require_page_user), db: Session = Depends(get_db)):
    if user.role != RISK_MANAGER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Risk manager role required")
    reset_database(db)
    return RedirectResponse("/prices", status_code=status.HTTP_303_SEE_OTHER)


# ---------- profile ----------


def _profile_response(request, db, user, form_email, status_="idle", error_message=None):
    ctx = _base_ctx(request, db, user)
    ctx.update(form_email=form_email, status=status_, error_message=error_message, oob_nav=False)
    if not request.headers.get("HX-Request"):
        return templates.TemplateResponse(request, "profile.html", ctx)
    # HTMX swap of #profile-panel; on success also refresh the nav email out of band.
    ctx["oob_nav"] = status_ == "success"
    return templates.TemplateResponse(request, "_profile_form.html", ctx)


@router.get("/profile/edit", response_class=HTMLResponse)
def profile_page(
    request: Request,
    user: User = Depends(require_page_user),
    db: Session = Depends(get_db),
):
    ctx = _base_ctx(request, db, user)
    ctx.update(form_email=user.email or "", status="idle", error_message=None, oob_nav=False)
    return templates.TemplateResponse(request, "profile.html", ctx)


@router.post("/profile/edit", response_class=HTMLResponse)
def profile_submit(
    request: Request,
    email: str = Form(""),
    user: User = Depends(require_page_user),
    db: Session = Depends(get_db),
):
    # An empty field clears the email (a5); anything else goes through the shared validation.
    value = email if email.strip() else None
    try:
        profile.update_email(db, user, value)
    except (profile.ProfileValidationError, profile.EmailConflictError) as e:
        return _profile_response(request, db, user, email, "error", e.message)
    return _profile_response(request, db, user, user.email or "", "success")
