"""Database access shared by the API and the pages."""

from datetime import datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, Contract, Trade
from app.services.calculations import AccountSummary, summarize_account


class TradeValidationError(ValueError):
    def __init__(self, errors: dict[str, str]):
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


def get_account_or_404(db: Session, account_id: int) -> Account:
    account = db.get(Account, account_id)
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    return account


def list_accounts(db: Session) -> list[Account]:
    return list(db.scalars(select(Account).order_by(Account.id)))


def list_contracts(db: Session) -> list[Contract]:
    return list(db.scalars(select(Contract).order_by(Contract.symbol)))


def contracts_by_symbol(db: Session) -> dict[str, Contract]:
    return {c.symbol: c for c in list_contracts(db)}


def account_summary(db: Session, account: Account) -> AccountSummary:
    trades = db.scalars(
        select(Trade)
        .where(Trade.account_id == account.id)
        .order_by(Trade.executed_at, Trade.id)
    )
    return summarize_account(account.cash_balance, trades, contracts_by_symbol(db))


def list_trades(db: Session, account_id: int, symbol: str | None = None) -> list[Trade]:
    q = select(Trade).where(Trade.account_id == account_id)
    if symbol:
        q = q.where(Trade.symbol == symbol.upper())
    return list(db.scalars(q.order_by(Trade.executed_at.desc(), Trade.id.desc())))


def validate_trade_input(
    db: Session, symbol: str, side: str, quantity: str | int, price: str | Decimal
) -> tuple[str, str, int, Decimal]:
    """Validate raw input (from a form or JSON). Raises TradeValidationError."""
    errors: dict[str, str] = {}

    symbol = (symbol or "").strip().upper()
    if db.get(Contract, symbol) is None:
        errors["symbol"] = "Unknown symbol. Choose one of: " + ", ".join(contracts_by_symbol(db))

    side = (side or "").strip().upper()
    if side not in ("BUY", "SELL"):
        errors["side"] = "Side must be BUY or SELL."

    qty: int = 0
    try:
        qty_dec = Decimal(str(quantity).strip())
        if qty_dec != qty_dec.to_integral_value():
            raise ValueError
        qty = int(qty_dec)
        if qty <= 0:
            errors["quantity"] = "Quantity must be greater than 0."
    except Exception:
        errors["quantity"] = "Quantity must be a whole number."

    px = Decimal("0")
    try:
        px = Decimal(str(price).strip())
        if not px.is_finite() or px <= 0:
            errors["price"] = "Price must be greater than 0."
    except Exception:
        errors["price"] = "Price must be a number."

    if errors:
        raise TradeValidationError(errors)
    return symbol, side, qty, px


def add_trade(
    db: Session, account: Account, symbol: str, side: str, quantity, price
) -> Trade:
    symbol, side, qty, px = validate_trade_input(db, symbol, side, quantity, price)
    trade = Trade(
        account_id=account.id,
        symbol=symbol,
        side=side,
        quantity=qty,
        price=px,
        executed_at=datetime.now().replace(microsecond=0),
    )
    db.add(trade)
    db.commit()
    db.refresh(trade)
    return trade


def set_price(db: Session, symbol: str, price) -> Contract:
    contract = db.get(Contract, (symbol or "").upper())
    if contract is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown contract")
    try:
        px = Decimal(str(price).strip())
        if not px.is_finite() or px <= 0:
            raise ValueError
    except Exception as exc:
        raise TradeValidationError({"price": "Price must be greater than 0."}) from exc
    contract.last_price = px
    db.commit()
    db.refresh(contract)
    return contract
