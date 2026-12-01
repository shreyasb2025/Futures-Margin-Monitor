import os
import warnings
from collections.abc import Iterator

from sqlalchemy import create_engine, exc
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


def init_db() -> None:
    from app import models  # noqa: F401  (register models)

    Base.metadata.create_all(bind=engine)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
