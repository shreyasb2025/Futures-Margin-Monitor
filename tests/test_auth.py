import pytest

TRADE = {"symbol": "ES", "side": "BUY", "quantity": 1, "price": "5200"}


# ---- login / logout ----


def test_login_and_me(client):
    r = client.post("/api/auth/login", json={"username": "trader_a", "password": "demo1234"})
    assert r.status_code == 200
    assert r.json()["role"] == "trader"
    me = client.get("/api/auth/me").json()
    assert me["username"] == "trader_a" and me["account_id"] == 1
    assert "password_hash" not in me


def test_bad_password_returns_401_and_no_session(client):
    r = client.post("/api/auth/login", json={"username": "trader_a", "password": "nope"})
    assert r.status_code == 401
    assert "mm_session" not in client.cookies
    assert client.get("/api/auth/me").status_code == 401


def test_unknown_user_returns_401(client):
    r = client.post("/api/auth/login", json={"username": "ghost", "password": "demo1234"})
    assert r.status_code == 401


def test_logout_clears_session(trader_a):
    assert trader_a.get("/api/auth/me").status_code == 200
    assert trader_a.post("/api/auth/logout").status_code == 200
    assert trader_a.get("/api/auth/me").status_code == 401


def test_login_page_wrong_password_shows_inline_error(client):
    r = client.post("/login", data={"username": "trader_a", "password": "wrong"})
    assert r.status_code == 401
    assert "Invalid username or password." in r.text
    assert "mm_session" not in client.cookies
    assert client.get("/", follow_redirects=False).status_code == 303


def test_login_page_success_redirects_to_dashboard(client):
    r = client.post(
        "/login", data={"username": "trader_a", "password": "demo1234"}, follow_redirects=False
    )
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert client.get("/").status_code == 200


def test_passwords_are_hashed(client):
    from app.database import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        for u in db.query(User):
            assert u.password_hash != "demo1234"
            assert u.password_hash.startswith("$2")


# ---- anonymous access ----


@pytest.mark.parametrize("path", ["/", "/trades", "/prices", "/partials/dashboard"])
def test_pages_redirect_to_login(client, path):
    r = client.get(path, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_htmx_request_gets_hx_redirect(client):
    r = client.get("/partials/dashboard", headers={"HX-Request": "true"}, follow_redirects=False)
    assert r.headers.get("HX-Redirect") == "/login"


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/accounts/1/summary"),
        ("get", "/api/accounts/1/positions"),
        ("get", "/api/accounts/1/trades"),
        ("post", "/api/accounts/1/trades"),
        ("get", "/api/contracts"),
        ("post", "/api/contracts/ES/price"),
        ("post", "/api/admin/reset"),
        ("get", "/api/auth/me"),
    ],
)
def test_api_returns_401_when_anonymous(client, method, path):
    kwargs = {"json": TRADE} if method == "post" else {}
    r = getattr(client, method)(path, **kwargs)
    assert r.status_code == 401


def test_login_and_health_are_open(client):
    assert client.get("/login").status_code == 200
    assert client.get("/health").status_code == 200


# ---- role table (spec section 6) ----

# Row: view dashboard, positions and trades


@pytest.mark.parametrize("endpoint", ["summary", "positions", "trades"])
def test_trader_views_own_account_only(trader_a, endpoint):
    assert trader_a.get(f"/api/accounts/1/{endpoint}").status_code == 200
    assert trader_a.get(f"/api/accounts/2/{endpoint}").status_code == 403


def test_trader_b_sees_only_own_data(trader_b):
    assert trader_b.get("/api/accounts/2/summary").json()["account_name"] == "Demo Trader B"
    assert trader_b.get("/api/accounts/1/summary").status_code == 403
    assert trader_b.get("/?account_id=1").status_code == 403
    assert "Demo Trader B" in trader_b.get("/").text


@pytest.mark.parametrize("account_id", [1, 2])
@pytest.mark.parametrize("endpoint", ["summary", "positions", "trades"])
def test_risk_manager_views_all_accounts(risk_mgr, account_id, endpoint):
    assert risk_mgr.get(f"/api/accounts/{account_id}/{endpoint}").status_code == 200


def test_risk_manager_dashboard_has_account_picker(risk_mgr):
    r = risk_mgr.get("/?account_id=2")
    assert r.status_code == 200
    assert 'name="account_id"' in r.text and "Demo Trader B" in r.text


# Row: add a trade


def test_trader_can_trade_own_account_only(trader_a):
    assert trader_a.post("/api/accounts/1/trades", json=TRADE).status_code == 201
    assert trader_a.post("/api/accounts/2/trades", json=TRADE).status_code == 403


def test_risk_manager_cannot_add_trades(risk_mgr):
    assert risk_mgr.post("/api/accounts/1/trades", json=TRADE).status_code == 403
    assert risk_mgr.post("/api/accounts/2/trades", json=TRADE).status_code == 403
    page = risk_mgr.get("/trades").text
    assert "Add trade" not in page
    assert risk_mgr.post("/trades", data={**TRADE, "quantity": "1"}).status_code == 403


# Row: view contracts and prices


@pytest.mark.parametrize("who", ["trader_a", "risk_mgr"])
def test_everyone_views_contracts(request, who):
    c = request.getfixturevalue(who)
    assert c.get("/api/contracts").status_code == 200
    assert c.get("/prices").status_code == 200


# Row: change a price


def test_only_risk_manager_changes_price(trader_a):
    assert trader_a.post("/api/contracts/ES/price", json={"price": "5000"}).status_code == 403
    assert trader_a.post("/prices/ES", data={"price": "5000"}).status_code == 403


def test_risk_manager_changes_price(risk_mgr):
    assert risk_mgr.post("/api/contracts/ES/price", json={"price": "5000"}).status_code == 200


# Row: reset seed data


def test_only_risk_manager_resets(trader_a):
    assert trader_a.post("/api/admin/reset").status_code == 403


def test_risk_manager_resets(risk_mgr):
    assert risk_mgr.post("/api/admin/reset").status_code == 200
