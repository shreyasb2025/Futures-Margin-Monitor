from decimal import Decimal

D = Decimal


def _num(v) -> Decimal:
    return D(str(v))


def test_health_is_open(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


# ---- seed state ----


def test_seed_summary_for_trader_a(trader_a):
    s = trader_a.get("/api/accounts/1/summary").json()
    assert s["account_name"] == "Demo Trader A"
    assert _num(s["cash_balance"]) == D("250000.00")
    assert _num(s["realized_pnl"]) == D("6150.00")
    assert _num(s["unrealized_pnl"]) == D("7650.00")
    assert _num(s["total_pnl"]) == D("13800.00")
    assert _num(s["equity"]) == D("263800.00")
    assert _num(s["margin_required"]) == D("155000.00")
    assert _num(s["excess_margin"]) == D("108800.00")
    util = _num(s["margin_utilization_pct"])
    assert util == D("58.76")
    assert D("55") <= util <= D("65")


def test_seed_positions_for_trader_a(trader_a):
    rows = trader_a.get("/api/accounts/1/positions").json()
    by_sym = {r["symbol"]: r for r in rows}
    assert set(by_sym) == {"ES", "NQ", "CL", "ZN"}  # GC fully closed
    assert by_sym["ES"]["net_quantity"] == 6 and by_sym["ES"]["side"] == "LONG"
    assert by_sym["NQ"]["net_quantity"] == -2 and by_sym["NQ"]["side"] == "SHORT"
    assert _num(by_sym["ES"]["average_entry_price"]) == D("5182.5")
    assert _num(by_sym["ES"]["realized_pnl"]) == D("2750.00")
    assert _num(by_sym["CL"]["unrealized_pnl"]) == D("-1600.00")
    assert _num(by_sym["ZN"]["margin_required"]) == D("22000.00")


def test_trades_newest_first_and_filter(trader_a):
    trades = trader_a.get("/api/accounts/1/trades").json()
    assert len(trades) == 15
    times = [t["executed_at"] for t in trades]
    assert times == sorted(times, reverse=True)

    es = trader_a.get("/api/accounts/1/trades", params={"symbol": "ES"}).json()
    assert len(es) == 4
    assert all(t["symbol"] == "ES" for t in es)


def test_contracts_list(trader_a):
    contracts = trader_a.get("/api/contracts").json()
    assert [c["symbol"] for c in contracts] == ["CL", "ES", "GC", "NQ", "ZN"]
    es = next(c for c in contracts if c["symbol"] == "ES")
    assert _num(es["maintenance_margin"]) == D("10800.00")  # 90% of initial


# ---- trade creation ----


def test_create_trade_updates_positions_and_margin(trader_a):
    r = trader_a.post(
        "/api/accounts/1/trades",
        json={"symbol": "GC", "side": "BUY", "quantity": 2, "price": "2350.00"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["symbol"] == "GC" and body["quantity"] == 2

    rows = {p["symbol"]: p for p in trader_a.get("/api/accounts/1/positions").json()}
    assert rows["GC"]["net_quantity"] == 2
    s = trader_a.get("/api/accounts/1/summary").json()
    assert _num(s["margin_required"]) == D("173000.00")
    assert len(trader_a.get("/api/accounts/1/trades").json()) == 16


def test_closing_position_moves_pnl_to_realized(trader_a):
    r = trader_a.post(
        "/api/accounts/1/trades",
        json={"symbol": "ES", "side": "SELL", "quantity": 6, "price": "5200.00"},
    )
    assert r.status_code == 201
    rows = {p["symbol"] for p in trader_a.get("/api/accounts/1/positions").json()}
    assert "ES" not in rows
    s = trader_a.get("/api/accounts/1/summary").json()
    # ES unrealized 5,250 is now realized: 6,150 + 5,250
    assert _num(s["realized_pnl"]) == D("11400.00")
    assert _num(s["unrealized_pnl"]) == D("2400.00")
    assert _num(s["total_pnl"]) == D("13800.00")  # same total, just moved


def test_trade_allowed_even_if_excess_margin_goes_negative(trader_a):
    r = trader_a.post(
        "/api/accounts/1/trades",
        json={"symbol": "NQ", "side": "SELL", "quantity": 10, "price": "18100"},
    )
    assert r.status_code == 201
    s = trader_a.get("/api/accounts/1/summary").json()
    assert _num(s["excess_margin"]) < 0


def test_create_trade_validation_errors(trader_a):
    bad = [
        {"symbol": "ES", "side": "BUY", "quantity": 0, "price": "5200"},
        {"symbol": "ES", "side": "BUY", "quantity": -1, "price": "5200"},
        {"symbol": "ES", "side": "BUY", "quantity": 1.5, "price": "5200"},
        {"symbol": "ES", "side": "BUY", "quantity": 1, "price": "0"},
        {"symbol": "ES", "side": "BUY", "quantity": 1, "price": "-5"},
        {"symbol": "XX", "side": "BUY", "quantity": 1, "price": "100"},
        {"symbol": "ES", "side": "HOLD", "quantity": 1, "price": "100"},
    ]
    for payload in bad:
        r = trader_a.post("/api/accounts/1/trades", json=payload)
        assert r.status_code == 422, payload
    assert len(trader_a.get("/api/accounts/1/trades").json()) == 15


def test_unknown_symbol_error_message(trader_a):
    r = trader_a.post(
        "/api/accounts/1/trades",
        json={"symbol": "XX", "side": "BUY", "quantity": 1, "price": "100"},
    )
    assert r.status_code == 422
    assert "Unknown symbol" in r.text


# ---- prices and reset ----


def test_price_change_moves_unrealized_and_utilization(risk_mgr):
    before = risk_mgr.get("/api/accounts/1/summary").json()
    r = risk_mgr.post("/api/contracts/ES/price", json={"price": "5100.00"})
    assert r.status_code == 200
    assert _num(r.json()["last_price"]) == D("5100")
    after = risk_mgr.get("/api/accounts/1/summary").json()
    # ES long 6 x 100 pts x 50 = -30,000
    assert _num(after["unrealized_pnl"]) == _num(before["unrealized_pnl"]) - D("30000")
    assert _num(after["margin_utilization_pct"]) > _num(before["margin_utilization_pct"])


def test_price_validation(risk_mgr):
    assert risk_mgr.post("/api/contracts/ES/price", json={"price": "0"}).status_code == 422
    assert risk_mgr.post("/api/contracts/XX/price", json={"price": "1"}).status_code == 404


def test_reset_restores_exact_seed_state(client):
    client.post("/api/auth/login", json={"username": "risk_mgr", "password": "demo1234"})
    seed_summary = client.get("/api/accounts/1/summary").json()
    seed_trades = client.get("/api/accounts/1/trades").json()
    seed_contracts = client.get("/api/contracts").json()

    client.post("/api/contracts/CL/price", json={"price": "70"})
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "trader_a", "password": "demo1234"})
    client.post(
        "/api/accounts/1/trades", json={"symbol": "CL", "side": "BUY", "quantity": 1, "price": "70"}
    )
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "risk_mgr", "password": "demo1234"})
    assert client.get("/api/accounts/1/summary").json() != seed_summary

    assert client.post("/api/admin/reset").status_code == 200
    assert client.get("/api/accounts/1/summary").json() == seed_summary
    assert client.get("/api/accounts/1/trades").json() == seed_trades
    assert client.get("/api/contracts").json() == seed_contracts


def test_missing_account_returns_404(risk_mgr):
    assert risk_mgr.get("/api/accounts/999/summary").status_code == 404


# ---- pages (smoke) ----


def test_dashboard_page_renders(trader_a):
    r = trader_a.get("/")
    assert r.status_code == 200
    assert "Demo Trader A" in r.text
    assert "$155,000.00" in r.text
    assert "58.76%" in r.text


def test_trade_form_htmx_post_returns_updated_workspace(trader_a):
    r = trader_a.post(
        "/trades",
        data={"symbol": "GC", "side": "BUY", "quantity": "1", "price": "2350"},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 200
    assert 'id="workspace"' in r.text
    assert "Added BUY 1 GC" in r.text
    assert "$164,000.00" in r.text  # margin went up by 9,000


def test_trade_form_shows_inline_errors(trader_a):
    r = trader_a.post(
        "/trades",
        data={"symbol": "ZZ", "side": "BUY", "quantity": "0", "price": "-1"},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 200
    assert "Unknown symbol" in r.text
    assert "Quantity must be greater than 0." in r.text
    assert "Price must be greater than 0." in r.text


def test_prices_page_editable_only_for_risk_manager(client):
    client.post("/api/auth/login", json={"username": "trader_a", "password": "demo1234"})
    assert "hx-post=\"/prices/ES\"" not in client.get("/prices").text
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "risk_mgr", "password": "demo1234"})
    assert "hx-post=\"/prices/ES\"" in client.get("/prices").text
    r = client.post("/prices/ES", data={"price": "5250"})
    assert r.status_code == 200 and "Saved" in r.text
