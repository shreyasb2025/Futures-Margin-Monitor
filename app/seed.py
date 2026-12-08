"""Synthetic seed data. All numbers are made up for the demo; not real exchange values."""

from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.models import Account, Contract, Trade, User
from app.services.auth import hash_password

D = Decimal

# symbol, name, multiplier, tick size, initial margin, starting price
CONTRACTS = [
    ("ES", "E-mini S&P 500", D("50"), D("0.25"), D("12000"), D("5200.00")),
    ("NQ", "E-mini Nasdaq-100", D("20"), D("0.25"), D("17500"), D("18100.00")),
    ("CL", "Crude Oil", D("1000"), D("0.01"), D("6500"), D("78.50")),
    ("GC", "Gold", D("100"), D("0.10"), D("9000"), D("2350.00")),
    ("ZN", "10-Year Treasury Note", D("1000"), D("0.015625"), D("2200"), D("110.50")),
]
MAINTENANCE_RATIO = D("0.90")

ACCOUNTS = [
    (1, "Demo Trader A", D("250000.00")),
    (2, "Demo Trader B", D("150000.00")),
]

# account_id, symbol, side, quantity, price
TRADES = [
    # Demo Trader A: ends long 6 ES, short 2 NQ, long 4 CL, flat GC, long 10 ZN
    (1, "ES", "BUY", 4, "5175.00"),
    (1, "ES", "BUY", 2, "5190.00"),
    (1, "GC", "BUY", 1, "2330.00"),
    (1, "NQ", "SELL", 2, "18160.00"),
    (1, "CL", "BUY", 3, "79.10"),
    (1, "ES", "BUY", 2, "5190.00"),
    (1, "ZN", "BUY", 6, "110.25"),
    (1, "GC", "BUY", 1, "2340.00"),
    (1, "NQ", "SELL", 1, "18130.00"),
    (1, "CL", "BUY", 2, "78.60"),
    (1, "ZN", "BUY", 4, "110.375"),
    (1, "ES", "SELL", 2, "5210.00"),  # partial close of ES long
    (1, "GC", "SELL", 2, "2348.50"),  # full close of GC
    (1, "NQ", "BUY", 1, "18080.00"),  # partial close of NQ short
    (1, "CL", "SELL", 1, "78.20"),  # partial close of CL long at a loss
    # Demo Trader B: ends long 2 GC, short 1 CL
    (2, "GC", "BUY", 2, "2340.00"),
    (2, "CL", "SELL", 2, "79.00"),
    (2, "GC", "BUY", 1, "2355.00"),
    (2, "CL", "BUY", 1, "78.80"),
    (2, "GC", "SELL", 1, "2352.00"),
]
TRADE_START = datetime(2026, 11, 30, 14, 30, 0)

DEMO_PASSWORD = "demo1234"  # local demo use only
# id, username, role, account_id, email (reserved example.org domain; distinct per user)
USERS = [
    (1, "trader_a", "trader", 1, "trader_a@example.org"),
    (2, "trader_b", "trader", 2, "trader_b@example.org"),
    (3, "risk_mgr", "risk_manager", None, "risk_mgr@example.org"),
]


def reset_database(db: Session) -> None:
    """Wipe all tables and reload the exact seed state."""
    for model in (Trade, User, Account, Contract):
        db.execute(delete(model))

    for symbol, name, mult, tick, im, price in CONTRACTS:
        db.add(
            Contract(
                symbol=symbol,
                name=name,
                multiplier=mult,
                tick_size=tick,
                initial_margin=im,
                maintenance_margin=(im * MAINTENANCE_RATIO).quantize(D("0.01")),
                last_price=price,
            )
        )
    for acct_id, name, cash in ACCOUNTS:
        db.add(Account(id=acct_id, name=name, cash_balance=cash))
    db.flush()

    password_hash = hash_password(DEMO_PASSWORD)
    for user_id, username, role, acct_id, email in USERS:
        db.add(
            User(
                id=user_id,
                username=username,
                password_hash=password_hash,
                role=role,
                account_id=acct_id,
                email=email,
            )
        )

    for i, (acct_id, symbol, side, qty, price) in enumerate(TRADES, start=1):
        db.add(
            Trade(
                id=i,
                account_id=acct_id,
                symbol=symbol,
                side=side,
                quantity=qty,
                price=D(price),
                executed_at=TRADE_START + timedelta(minutes=17 * i),
            )
        )
    db.commit()


def seed_if_empty(db: Session) -> bool:
    if db.scalar(select(Account.id).limit(1)) is None:
        reset_database(db)
        return True
    return False


def backfill_seed_emails(db: Session) -> int:
    """Give existing seed users their seed email after users.email was just added.

    Only rows whose email is still NULL are touched. Returns the number of rows updated.
    """
    updated = 0
    for _, username, _, _, email in USERS:
        result = db.execute(
            update(User).where(User.username == username, User.email.is_(None)).values(email=email)
        )
        updated += result.rowcount
    db.commit()
    return updated
