import os

# Must be set before the app (and its engine) is imported.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("SESSION_SECRET", "test-secret")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import DEMO_PASSWORD, reset_database  # noqa: E402


@pytest.fixture()
def client():
    with TestClient(app) as c:
        with SessionLocal() as db:
            reset_database(db)
        yield c


def _login(client: TestClient, username: str) -> TestClient:
    r = client.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture()
def trader_a(client):
    return _login(client, "trader_a")


@pytest.fixture()
def trader_b(client):
    return _login(client, "trader_b")


@pytest.fixture()
def risk_mgr(client):
    return _login(client, "risk_mgr")
