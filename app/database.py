import os
import warnings
from collections.abc import Iterator

from sqlalchemy import Connection, Engine, create_engine, exc, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

# SQLite stores NUMERIC as floats; SQLAlchemy converts back to Decimal on read.
warnings.filterwarnings("ignore", category=exc.SAWarning, message=".*Decimal objects natively.*")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./margin_monitor.db")

_engine_kwargs: dict = {"connect_args": {"check_same_thread": False}}
if DATABASE_URL in ("sqlite://", "sqlite:///:memory:"):
    # In-memory database shared across threads (used by tests).
    _engine_kwargs["poolclass"] = StaticPool

engine = create_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> bool:
    """Create missing tables, then upgrade an older users table in place.

    Returns True when users.email was just added, so the caller can back-fill seed emails.
    """
    from app import models  # noqa: F401  (register models)

    Base.metadata.create_all(bind=engine)
    return ensure_user_email_column(engine)


def ensure_user_email_column(bind: Engine | Connection) -> bool:
    """Add users.email and its unique index to a database created before they existed.

    create_all never alters an existing table, so this idempotent additive step upgrades
    local databases in place. Returns True when the column was added, False when present.
    """
    if "email" in {c["name"] for c in inspect(bind).get_columns("users")}:
        return False
    if isinstance(bind, Engine):
        with bind.begin() as conn:
            _add_user_email_column(conn)
    else:
        _add_user_email_column(bind)
    return True


def _add_user_email_column(conn: Connection) -> None:
    conn.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR(255)"))
    duplicates = (
        conn.execute(
            text("SELECT email FROM users WHERE email IS NOT NULL GROUP BY email HAVING COUNT(*) > 1")
        )
        .scalars()
        .all()
    )
    if duplicates:
        raise RuntimeError(f"Cannot add unique index uq_users_email: {len(duplicates)} duplicate emails")
    conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email ON users (email)"))


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
