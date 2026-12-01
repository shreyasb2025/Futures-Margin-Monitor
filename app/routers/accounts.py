from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Account, User
from app.schemas import PositionOut, SummaryOut, TradeIn, TradeOut
from app.services import portfolio
from app.services.auth import check_trade_account, check_view_account, require_api_user

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


def viewable_account(
    account_id: int,
    user: User = Depends(require_api_user),
    db: Session = Depends(get_db),
) -> Account:
    check_view_account(user, account_id)
    return portfolio.get_account_or_404(db, account_id)


def tradable_account(
    account_id: int,
    user: User = Depends(require_api_user),
    db: Session = Depends(get_db),
) -> Account:
    check_trade_account(user, account_id)
    return portfolio.get_account_or_404(db, account_id)


@router.get("/{account_id}/summary", response_model=SummaryOut)
def get_summary(account: Account = Depends(viewable_account), db: Session = Depends(get_db)):
    s = portfolio.account_summary(db, account)
    return SummaryOut(
        account_id=account.id,
        account_name=account.name,
        cash_balance=s.cash_balance,
        equity=s.equity,
        margin_required=s.margin_required,
        excess_margin=s.excess_margin,
        margin_utilization_pct=s.margin_utilization_pct,
        realized_pnl=s.realized_pnl,
        unrealized_pnl=s.unrealized_pnl,
        total_pnl=s.total_pnl,
    )


@router.get("/{account_id}/positions", response_model=list[PositionOut])
def get_positions(account: Account = Depends(viewable_account), db: Session = Depends(get_db)):
    s = portfolio.account_summary(db, account)
    return [
        PositionOut(
            symbol=p.symbol,
            name=p.name,
            side=p.side,
            net_quantity=p.net_quantity,
            average_entry_price=round(p.average_entry_price, 6),
            last_price=p.last_price,
            unrealized_pnl=p.unrealized_pnl,
            realized_pnl=p.realized_pnl,
            margin_required=p.margin_required,
        )
        for p in s.positions
    ]


@router.get("/{account_id}/trades", response_model=list[TradeOut])
def get_trades(
    symbol: str | None = None,
    account: Account = Depends(viewable_account),
    db: Session = Depends(get_db),
):
    return portfolio.list_trades(db, account.id, symbol)


@router.post("/{account_id}/trades", response_model=TradeOut, status_code=status.HTTP_201_CREATED)
def create_trade(
    body: TradeIn,
    account: Account = Depends(tradable_account),
    db: Session = Depends(get_db),
):
    try:
        return portfolio.add_trade(db, account, body.symbol, body.side, body.quantity, body.price)
    except portfolio.TradeValidationError as e:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[{"loc": ["body", k], "msg": v} for k, v in e.errors.items()],
        ) from e
