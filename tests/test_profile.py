"""WP-01 / FR-1: optional user email (schema, seed, profile service, API, nav, edit-profile page)."""

import sqlite3

import pytest
from sqlalchemy import create_engine, inspect, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine, ensure_user_email_column, get_db
from app.main import app
from app.models import User
from app.seed import DEMO_PASSWORD, backfill_seed_emails, reset_database
from app.services import profile


def _login(client, username: str):
    r = client.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return client


# ---- schema (T-01) ----


def test_users_table_gains_nullable_email_and_keeps_existing_columns(client):
    """WP-01-TC-01"""
    columns = {c["name"]: c for c in inspect(engine).get_columns("users")}
    assert {"username", "password_hash", "role", "account_id"} <= set(columns)
    assert columns["email"]["nullable"] is True
    assert Base.metadata.tables["users"].columns["email"].type.length == 255

    r = client.post("/api/auth/login", json={"username": "trader_a", "password": DEMO_PASSWORD})
    assert r.status_code == 200


def test_email_has_unique_index(client):
    indexes = {i["name"]: i for i in inspect(engine).get_indexes("users")}
    assert indexes["uq_users_email"]["unique"]
    assert indexes["uq_users_email"]["column_names"] == ["email"]


OLD_USERS = [
    (1, "trader_a", "x", "trader", 1),
    (2, "trader_b", "x", "trader", 2),
    (3, "risk_mgr", "x", "risk_manager", None),
]


def _old_schema_db(path) -> None:
    """A database file as created before FR-1: users has no email column."""
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE accounts (id INTEGER PRIMARY KEY, name VARCHAR(100), cash_balance NUMERIC(18, 2));
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            username VARCHAR(50) UNIQUE,
            password_hash VARCHAR(100),
            role VARCHAR(20),
            account_id INTEGER REFERENCES accounts (id)
        );
        INSERT INTO accounts VALUES (1, 'Demo Trader A', 250000), (2, 'Demo Trader B', 150000);
        """
    )
    con.executemany("INSERT INTO users VALUES (?, ?, ?, ?, ?)", OLD_USERS)
    con.commit()
    con.close()


def test_ensure_user_email_column_upgrades_old_database_and_is_idempotent(tmp_path):
    """WP-01-TC-06 (schema half)"""
    db_file = tmp_path / "old.db"
    _old_schema_db(db_file)
    old_engine = create_engine(f"sqlite:///{db_file}")
    try:
        Base.metadata.create_all(bind=old_engine)  # as init_db: leaves the existing users table alone
        assert ensure_user_email_column(old_engine) is True

        insp = inspect(old_engine)
        columns = {c["name"]: c for c in insp.get_columns("users")}
        assert columns["email"]["nullable"] is True
        indexes = {i["name"]: i for i in insp.get_indexes("users")}
        assert indexes["uq_users_email"]["unique"]

        with old_engine.connect() as conn:
            rows = conn.exec_driver_sql(
                "SELECT id, username, password_hash, role, account_id FROM users ORDER BY id"
            ).all()
        assert [tuple(r) for r in rows] == OLD_USERS

        # backfill half (T-02): runs on the start that added the column
        with Session(old_engine) as db:
            assert backfill_seed_emails(db) == 3
            assert _emails(db) == SEED_EMAILS

        assert ensure_user_email_column(old_engine) is False  # second run: no change, no error
        with old_engine.connect() as conn:
            assert len(conn.exec_driver_sql("SELECT * FROM users").all()) == 3
    finally:
        old_engine.dispose()


def test_backfill_only_fills_missing_seed_emails(client):
    with SessionLocal() as db:
        db.execute(update(User).where(User.username == "trader_a").values(email=None))
        db.execute(update(User).where(User.username == "trader_b").values(email="kept@example.org"))
        db.commit()
        assert backfill_seed_emails(db) == 1
        emails = _emails(db)
    assert emails["trader_a"] == "trader_a@example.org"
    assert emails["trader_b"] == "kept@example.org"


# ---- seed data (T-02) ----

SEED_EMAILS = {
    "trader_a": "trader_a@example.org",
    "trader_b": "trader_b@example.org",
    "risk_mgr": "risk_mgr@example.org",
}


def _emails(db) -> dict[str, str | None]:
    return {u.username: u.email for u in db.scalars(select(User))}


def test_seed_users_have_distinct_example_org_emails(client):
    """WP-01-TC-15"""
    with SessionLocal() as db:
        reset_database(db)
        emails = _emails(db)
    assert emails == SEED_EMAILS
    assert len(set(emails.values())) == 3
    assert all(e.endswith("@example.org") for e in emails.values())


def test_admin_reset_restores_seed_emails(client):
    """WP-01-TC-16"""
    with SessionLocal() as db:
        db.execute(update(User).where(User.username == "trader_a").values(email="changed@example.org"))
        db.commit()
    _login(client, "risk_mgr")
    assert client.post("/api/admin/reset").status_code == 200
    _login(client, "trader_a")
    assert client.get("/api/auth/me").json()["email"] == "trader_a@example.org"


def test_ensure_user_email_column_is_noop_on_current_schema(tmp_path):
    fresh = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    try:
        Base.metadata.create_all(bind=fresh)
        assert ensure_user_email_column(fresh) is False
    finally:
        fresh.dispose()


# ---- profile service (T-03) ----

LOCAL_64 = "a" * 64
EMAIL_254 = LOCAL_64 + "@" + "b" * 63 + "." + "c" * 63 + "." + "d" * 57 + ".org"
EMAIL_255 = LOCAL_64 + "@" + "b" * 63 + "." + "c" * 63 + "." + "d" * 58 + ".org"


def test_email_fixtures_have_boundary_lengths():
    assert (len(EMAIL_254), len(EMAIL_255)) == (254, 255)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("  new.trader@example.org  ", "new.trader@example.org"),
        ("first.last+tag@sub.example.org", "first.last+tag@sub.example.org"),
        (LOCAL_64 + "@example.org", LOCAL_64 + "@example.org"),
        (EMAIL_254, EMAIL_254),
    ],
)
def test_normalize_email_accepts(value, expected):
    assert profile.normalize_email(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "not-an-email",
        "a@",
        "@example.org",
        "a@example",
        "a b@example.org",
        "a@-example.org",
        "a..b@example.org",
        '"quoted"@example.org',
        "<a@example.org>",
        "a" * 65 + "@example.org",
        EMAIL_255,
        42,
        ["a@example.org"],
    ],
)
def test_normalize_email_rejects(value):
    with pytest.raises(profile.ProfileValidationError) as exc:
        profile.normalize_email(value)
    assert (exc.value.field, exc.value.code) == ("email", "INVALID_EMAIL")
    assert exc.value.message


def test_update_email_sets_and_clears(client):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == "trader_a"))
        assert profile.update_email(db, user, " x@example.org ").email == "x@example.org"
        assert profile.update_email(db, user, None).email is None
    with SessionLocal() as db:
        assert _emails(db)["trader_a"] is None


def test_update_email_conflict_rolls_back(client):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == "trader_b"))
        with pytest.raises(profile.EmailConflictError):
            profile.update_email(db, user, "trader_a@example.org")
    with SessionLocal() as db:
        assert _emails(db) == SEED_EMAILS


def test_update_email_invalid_changes_nothing(client):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == "trader_a"))
        with pytest.raises(profile.ProfileValidationError):
            profile.update_email(db, user, "not-an-email")
    with SessionLocal() as db:
        assert _emails(db) == SEED_EMAILS


# ---- GET / PATCH /api/auth/me (T-04) ----


def _stored(username: str) -> str | None:
    with SessionLocal() as db:
        return _emails(db)[username]


def test_me_keeps_existing_fields(client):
    """WP-01-TC-02"""
    me = _login(client, "trader_a").get("/api/auth/me")
    assert me.status_code == 200
    body = me.json()
    assert (body["username"], body["role"], body["account_id"]) == ("trader_a", "trader", 1)
    assert "password_hash" not in body
    body = _login(client, "risk_mgr").get("/api/auth/me").json()
    assert (body["username"], body["role"], body["account_id"]) == ("risk_mgr", "risk_manager", None)
    assert "password_hash" not in body


def test_me_without_session_is_401_without_user_data(client):
    """WP-01-TC-03"""
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert not {"username", "role", "account_id", "email"} & set(r.json())


def test_user_without_email_signs_in_and_sees_pages(client):
    """WP-01-TC-05"""
    with SessionLocal() as db:
        db.execute(update(User).where(User.username == "trader_a").values(email=None))
        db.commit()
    _login(client, "trader_a")
    me = client.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["email"] is None
    assert client.get("/").status_code == 200


def test_several_users_may_have_null_email(client):
    """WP-01-TC-07"""
    for username in ("trader_a", "trader_b"):
        r = _login(client, username).patch("/api/auth/me", json={"email": None})
        assert r.status_code == 200 and r.json()["email"] is None
    assert _stored("trader_a") is None and _stored("trader_b") is None


def test_duplicate_email_is_409(client):
    """WP-01-TC-08"""
    r = _login(client, "trader_b").patch("/api/auth/me", json={"email": "trader_a@example.org"})
    assert r.status_code == 409
    assert r.json()["error"] == "EMAIL_CONFLICT" and r.json()["message"]
    assert _stored("trader_b") == "trader_b@example.org"
    assert _stored("trader_a") == "trader_a@example.org"


@pytest.mark.parametrize("username", ["trader_a", "trader_b", "risk_mgr"])
def test_me_matches_user_profile_contract(client, username):
    """WP-01-TC-09"""
    body = _login(client, username).get("/api/auth/me").json()
    assert {"id", "username", "role", "account_id", "email"} <= set(body)
    assert isinstance(body["username"], str) and isinstance(body["role"], str)
    assert body["account_id"] is None or isinstance(body["account_id"], int)
    assert body["email"] is None or isinstance(body["email"], str)


def test_me_returns_seeded_email(client):
    """WP-01-TC-10"""
    assert _login(client, "trader_a").get("/api/auth/me").json()["email"] == "trader_a@example.org"
    assert _login(client, "risk_mgr").get("/api/auth/me").json()["email"] == "risk_mgr@example.org"


def test_me_identity_comes_from_session_only(client):
    """WP-01-TC-11"""
    _login(client, "trader_a")
    for url in ("/api/auth/me?user_id=2", "/api/auth/me?username=trader_b"):
        r = client.get(url)
        assert r.status_code == 200
        assert r.json()["username"] == "trader_a"
        assert r.json()["email"] == "trader_a@example.org"
        assert "trader_b@example.org" not in r.text


@pytest.fixture()
def broken_db():
    """Install a get_db override whose session raises OperationalError from one method."""

    def install(method: str) -> None:
        def override():
            db = SessionLocal()

            def fail(*args, **kwargs):
                raise OperationalError("SELECT 1", {}, Exception("database is unavailable"))

            setattr(db, method, fail)
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override

    yield install
    app.dependency_overrides.pop(get_db, None)


def _assert_503(r) -> None:
    assert r.status_code == 503
    assert r.json()["error"] == "SERVICE_UNAVAILABLE"
    assert isinstance(r.json()["message"], str) and r.json()["message"]


def test_get_me_returns_503_when_database_unreachable(client, broken_db):
    """WP-01-TC-12"""
    _login(client, "trader_a")
    broken_db("get")
    _assert_503(client.get("/api/auth/me"))


def test_patch_me_returns_503_when_database_unreachable(client, broken_db):
    """WP-01-TC-30"""
    _login(client, "trader_a")
    broken_db("commit")
    _assert_503(client.patch("/api/auth/me", json={"email": "x@example.org"}))
    app.dependency_overrides.pop(get_db, None)
    assert _stored("trader_a") == "trader_a@example.org"


def test_patch_me_valid_email_is_trimmed_and_returned(client):
    """WP-01-TC-22"""
    r = _login(client, "trader_a").patch("/api/auth/me", json={"email": "  new.trader@example.org  "})
    assert r.status_code == 200
    body = r.json()
    assert (body["username"], body["role"], body["account_id"]) == ("trader_a", "trader", 1)
    assert body["email"] == "new.trader@example.org"
    assert client.get("/api/auth/me").json()["email"] == "new.trader@example.org"


def test_patch_me_null_clears_email(client):
    """WP-01-TC-23"""
    r = _login(client, "trader_a").patch("/api/auth/me", json={"email": None})
    assert r.status_code == 200 and r.json()["email"] is None
    assert client.get("/api/auth/me").json()["email"] is None


@pytest.mark.parametrize("bad", ["not-an-email", "a@", "@example.org", "a b@example.org", "", 42])
def test_patch_me_rejects_malformed_email(client, bad):
    """WP-01-TC-24"""
    r = _login(client, "trader_a").patch("/api/auth/me", json={"email": bad})
    assert r.status_code == 400
    body = r.json()
    assert body["error"] == "VALIDATION_ERROR"
    detail = body["details"][0]
    assert (detail["field"], detail["code"]) == ("email", "INVALID_EMAIL") and detail["message"]
    assert _stored("trader_a") == "trader_a@example.org"


def test_patch_me_length_boundary(client):
    """WP-01-TC-25"""
    _login(client, "trader_a")
    r = client.patch("/api/auth/me", json={"email": EMAIL_254})
    assert r.status_code == 200 and r.json()["email"] == EMAIL_254
    r = client.patch("/api/auth/me", json={"email": EMAIL_255})
    assert r.status_code == 400
    assert r.json()["error"] == "VALIDATION_ERROR"
    assert r.json()["details"][0]["code"] == "INVALID_EMAIL"
    assert _stored("trader_a") == EMAIL_254


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"json": {}},
        {"json": []},
        {"content": b"{not json", "headers": {"Content-Type": "application/json"}},
    ],
    ids=["no-body", "empty-object", "array", "malformed"],
)
def test_patch_me_rejects_empty_or_non_object_body(client, kwargs):
    """WP-01-TC-26"""
    r = _login(client, "trader_a").patch("/api/auth/me", **kwargs)
    assert r.status_code == 400
    assert r.json()["error"] == "EMPTY_BODY" and r.json()["details"] == []
    assert _stored("trader_a") == "trader_a@example.org"


@pytest.mark.parametrize("extra", [{"user_id": 2}, {"role": "risk_manager"}])
def test_patch_me_rejects_unknown_fields(client, extra):
    """WP-01-TC-27"""
    r = _login(client, "trader_a").patch("/api/auth/me", json={"email": "x@example.org", **extra})
    assert r.status_code == 400 and r.json()["error"] == "VALIDATION_ERROR"
    me = client.get("/api/auth/me").json()
    assert (me["role"], me["account_id"], me["email"]) == ("trader", 1, "trader_a@example.org")
    assert _stored("trader_b") == "trader_b@example.org"


def test_patch_me_without_session_is_401(client):
    """WP-01-TC-28"""
    r = client.patch("/api/auth/me", json={"email": "x@example.org"})
    assert r.status_code == 401
    with SessionLocal() as db:
        assert _emails(db) == SEED_EMAILS


def test_each_role_edits_only_own_email_and_role_rules_hold(client):
    """WP-01-TC-29"""
    _login(client, "risk_mgr")
    r = client.patch("/api/auth/me", json={"email": "risk.desk@example.org"})
    assert r.status_code == 200 and r.json()["username"] == "risk_mgr"
    assert client.get("/api/accounts/1/summary").status_code == 200
    with SessionLocal() as db:
        emails = _emails(db)
    assert emails["trader_a"] == "trader_a@example.org"
    assert emails["trader_b"] == "trader_b@example.org"
    assert emails["risk_mgr"] == "risk.desk@example.org"
    assert _login(client, "trader_a").get("/api/accounts/2/summary").status_code == 403


# ---- nav bar (T-05) ----

PAGES = ["/", "/trades", "/prices"]


def _nav(html: str) -> str:
    start = html.index('<nav class="topnav">')
    return html[start : html.index("</nav>", start)]


@pytest.mark.parametrize("path", PAGES)
def test_nav_still_shows_username_and_role(client, path):
    """WP-01-TC-04"""
    nav = _nav(_login(client, "trader_a").get(path).text)
    assert "trader_a" in nav and ">trader</span>" in nav
    nav = _nav(_login(client, "risk_mgr").get(path).text)
    assert "risk_mgr" in nav and "risk manager" in nav


@pytest.mark.parametrize("path", PAGES)
def test_nav_shows_email_after_username(client, path):
    """WP-01-TC-13"""
    nav = _nav(_login(client, "trader_a").get(path).text)
    element = '<span id="nav-email" class="email">trader_a@example.org</span>'
    assert element in nav
    assert nav.index("trader_a ") < nav.index(element)
    assert ">trader</span>" in nav


def test_nav_omits_email_when_not_set(client):
    """WP-01-TC-14"""
    with SessionLocal() as db:
        db.execute(update(User).where(User.username == "trader_a").values(email=None))
        db.commit()
    nav = _nav(_login(client, "trader_a").get("/").text)
    assert "trader_a" in nav and ">trader</span>" in nav
    # The #nav-email slot is always rendered (out-of-band swap target, AF-03); it is empty when unset.
    assert '<span id="nav-email" class="email"></span>' in nav
    assert "@" not in nav and "None" not in nav


def test_nav_links_to_edit_profile(client):
    nav = _nav(_login(client, "trader_a").get("/").text)
    assert '<a href="/profile/edit"' in nav and "Edit Profile" in nav


# ---- edit-profile page (T-06) ----

HX = {"HX-Request": "true"}


def test_edit_profile_page_shows_current_email_and_read_only_identity(client):
    """WP-01-TC-17"""
    _login(client, "trader_a")
    assert 'href="/profile/edit"' in _nav(client.get("/").text)
    r = client.get("/profile/edit")
    assert r.status_code == 200
    page = r.text
    assert "<h1>Edit Profile</h1>" in page
    assert '<input type="text" id="username" value="trader_a" disabled>' in page
    assert '<input type="text" id="role" value="trader" disabled>' in page
    assert '<label for="email">Email Address</label>' in page
    assert 'type="email" id="email" name="email" value="trader_a@example.org"' in page
    assert "Save Changes" in page
    assert '<a href="/">Cancel</a>' in page
    assert "Optional. Used for notifications." in page


def test_edit_profile_requires_session(client):
    """WP-01-TC-18"""
    r = client.get("/profile/edit", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    r = client.get("/profile/edit", headers=HX, follow_redirects=False)
    assert r.headers.get("HX-Redirect") == "/login"
    r = client.post("/profile/edit", data={"email": "x@example.org"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    with SessionLocal() as db:
        assert _emails(db) == SEED_EMAILS


def test_edit_profile_saves_valid_email_and_refreshes_nav(client):
    """WP-01-TC-19"""
    _login(client, "trader_a")
    r = client.post("/profile/edit", data={"email": "new.trader@example.org"}, headers=HX)
    assert r.status_code == 200
    assert "Your profile has been updated." in r.text
    assert 'name="email" value="new.trader@example.org"' in r.text
    assert '<span id="nav-email" class="email" hx-swap-oob="true">new.trader@example.org</span>' in r.text
    assert "<html" not in r.text  # partial, not a full page
    assert client.get("/api/auth/me").json()["email"] == "new.trader@example.org"


def test_edit_profile_without_htmx_returns_full_page(client):
    _login(client, "trader_a")
    r = client.post("/profile/edit", data={"email": "new.trader@example.org"})
    assert r.status_code == 200
    assert "<html" in r.text and "Your profile has been updated." in r.text
    assert "hx-swap-oob" not in r.text
    assert '<span id="nav-email" class="email">new.trader@example.org</span>' in _nav(r.text)


def test_edit_profile_invalid_email_shows_error_and_changes_nothing(client):
    """WP-01-TC-20"""
    _login(client, "trader_a")
    r = client.post("/profile/edit", data={"email": "not-an-email"}, headers=HX)
    assert r.status_code == 200
    assert 'class="banner error"' in r.text and "Invalid email address" in r.text
    assert 'name="email" value="not-an-email"' in r.text
    assert "hx-swap-oob" not in r.text
    assert client.get("/api/auth/me").json()["email"] == "trader_a@example.org"


def test_edit_profile_duplicate_email_shows_error(client):
    _login(client, "trader_b")
    r = client.post("/profile/edit", data={"email": "trader_a@example.org"}, headers=HX)
    assert r.status_code == 200
    assert 'class="banner error"' in r.text and "already used" in r.text
    assert _stored("trader_b") == "trader_b@example.org"


def test_edit_profile_empty_email_clears_it(client):
    """WP-01-TC-21"""
    _login(client, "trader_a")
    r = client.post("/profile/edit", data={"email": ""}, headers=HX)
    assert r.status_code == 200 and "Your profile has been updated." in r.text
    assert client.get("/api/auth/me").json()["email"] is None
    nav = _nav(client.get("/").text)
    assert '<span id="nav-email" class="email"></span>' in nav and "@" not in nav
