from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str
    account_id: int | None
    email: str | None = None


class ProfileUpdateIn(BaseModel):
    """PATCH /api/auth/me body. Documents the contract; the handler validates the raw body (a3)."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"minProperties": 1})

    email: str | None = Field(
        default=None,
        max_length=254,
        description="New email address (RFC 5321, max 254 characters, trimmed); null clears it.",
    )


class TradeIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=10)
    side: Literal["BUY", "SELL"]
    quantity: int = Field(gt=0)
    price: Decimal = Field(gt=0)


class TradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    symbol: str
    side: str
    quantity: int
    price: Decimal
    executed_at: datetime


class PriceIn(BaseModel):
    price: Decimal = Field(gt=0)


class ContractOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str
    multiplier: Decimal
    tick_size: Decimal
    initial_margin: Decimal
    maintenance_margin: Decimal
    last_price: Decimal


class PositionOut(BaseModel):
    symbol: str
    name: str
    side: str
    net_quantity: int
    average_entry_price: Decimal
    last_price: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    margin_required: Decimal


class SummaryOut(BaseModel):
    account_id: int
    account_name: str
    cash_balance: Decimal
    equity: Decimal
    margin_required: Decimal
    excess_margin: Decimal
    margin_utilization_pct: Decimal | None
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    total_pnl: Decimal
