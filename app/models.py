from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

MONEY = Numeric(18, 2)
PRICE = Numeric(18, 6)


# Each model names the ontology concept it stores (see ontology/margin-monitor.ttl).


class Account(Base):
    """Ontology: mm:Account"""

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    cash_balance: Mapped[Decimal] = mapped_column(MONEY)

    trades: Mapped[list["Trade"]] = relationship(back_populates="account")


class Contract(Base):
    """Ontology: mm:FuturesContract"""

    __tablename__ = "contracts"

    symbol: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    multiplier: Mapped[Decimal] = mapped_column(PRICE)
    tick_size: Mapped[Decimal] = mapped_column(PRICE)
    initial_margin: Mapped[Decimal] = mapped_column(MONEY)
    maintenance_margin: Mapped[Decimal] = mapped_column(MONEY)
    last_price: Mapped[Decimal] = mapped_column(PRICE)


class Trade(Base):
    """Ontology: mm:Trade. Positions (mm:Position) are derived from these rows, never stored."""

    __tablename__ = "trades"
    __table_args__ = (
        CheckConstraint("side IN ('BUY', 'SELL')", name="ck_trade_side"),
        CheckConstraint("quantity > 0", name="ck_trade_quantity"),
        CheckConstraint("price > 0", name="ck_trade_price"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("contracts.symbol"))
    side: Mapped[str] = mapped_column(String(4))
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(PRICE)
    executed_at: Mapped[datetime] = mapped_column(DateTime)

    account: Mapped[Account] = relationship(back_populates="trades")


class User(Base):
    """Ontology: mm:User (role values: mm:TraderRole, mm:RiskManagerRole)"""

    __tablename__ = "users"
    # Unique, but NULLs are not compared: any number of users may have no email (a1).
    __table_args__ = (Index("uq_users_email", "email", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    # Ontology: mm:email. NULL means "not set".
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
