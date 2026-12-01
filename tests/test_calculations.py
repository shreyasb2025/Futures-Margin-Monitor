from dataclasses import dataclass
from decimal import Decimal

import pytest

from app.services.calculations import (
    PositionState,
    account_equity,
    build_positions,
    excess_margin,
    margin_required,
    margin_utilization_pct,
    realized_pnl,
    summarize_account,
    unrealized_pnl,
)

D = Decimal


@dataclass
class T:
    symbol: str
    side: str
    quantity: int
    price: Decimal


@dataclass
class C:
    symbol: str
    name: str
    multiplier: Decimal
    initial_margin: Decimal
    last_price: Decimal


ES = C("ES", "E-mini S&P 500", D("50"), D("12000"), D("5200"))
CL = C("CL", "Crude Oil", D("1000"), D("6500"), D("78.50"))
CONTRACTS = {"ES": ES, "CL": CL}


# ---- single formulas ----


def test_unrealized_pnl_long():
    assert unrealized_pnl(D("5200"), D("5180"), 2, D("50")) == D("2000")


def test_unrealized_pnl_short():
    # Short 3 at 5200, price falls to 5190 -> profit
    assert unrealized_pnl(D("5190"), D("5200"), -3, D("50")) == D("1500")


def test_realized_pnl_long_and_short():
    assert realized_pnl(D("100"), D("101"), 2, D("1000"), is_long=True) == D("2000")
    assert realized_pnl(D("100"), D("101"), 2, D("1000"), is_long=False) == D("-2000")


def test_margin_required_uses_absolute_quantity():
    assert margin_required(3, D("12000")) == D("36000")
    assert margin_required(-3, D("12000")) == D("36000")
    assert margin_required(0, D("12000")) == D("0")


def test_equity_excess_and_utilization():
    equity = account_equity(D("100000"), D("5000"), D("-1000"))
    assert equity == D("104000")
    assert excess_margin(equity, D("52000")) == D("52000")
    assert margin_utilization_pct(D("52000"), equity) == D("50")


def test_utilization_is_none_when_equity_not_positive():
    assert margin_utilization_pct(D("1000"), D("0")) is None
    assert margin_utilization_pct(D("1000"), D("-5")) is None


# ---- average-cost position building ----


def test_average_entry_price_is_weighted():
    s = PositionState("ES")
    s.apply("BUY", 2, D("5100"), D("50"))
    s.apply("BUY", 1, D("5130"), D("50"))
    assert s.net_quantity == 3
    assert s.average_entry_price == D("5110")
    assert s.realized_pnl == 0


def test_partial_close_long_realizes_on_closed_quantity_only():
    s = PositionState("ES")
    s.apply("BUY", 4, D("5100"), D("50"))
    realized = s.apply("SELL", 1, D("5120"), D("50"))
    assert realized == D("1000")  # 20 pts x 1 x 50
    assert s.net_quantity == 3
    assert s.average_entry_price == D("5100")  # avg cost unchanged on reduce


def test_partial_close_short():
    s = PositionState("CL")
    s.apply("SELL", 3, D("80"), D("1000"))
    realized = s.apply("BUY", 2, D("79.5"), D("1000"))
    assert realized == D("1000")  # short profits when price falls
    assert s.net_quantity == -1


def test_full_close_moves_everything_to_realized():
    s = PositionState("ES")
    s.apply("BUY", 2, D("5100"), D("50"))
    s.apply("SELL", 2, D("5090"), D("50"))
    assert s.net_quantity == 0
    assert s.average_entry_price == 0
    assert s.realized_pnl == D("-1000")


def test_flip_through_zero_opens_new_position_at_trade_price():
    s = PositionState("ES")
    s.apply("BUY", 1, D("5100"), D("50"))
    s.apply("SELL", 3, D("5110"), D("50"))
    assert s.realized_pnl == D("500")
    assert s.net_quantity == -2
    assert s.average_entry_price == D("5110")


def test_build_positions_groups_by_symbol():
    states = build_positions(
        [T("ES", "BUY", 1, D("5100")), T("CL", "SELL", 2, D("79")), T("ES", "BUY", 1, D("5120"))],
        {"ES": D("50"), "CL": D("1000")},
    )
    assert states["ES"].net_quantity == 2
    assert states["ES"].average_entry_price == D("5110")
    assert states["CL"].net_quantity == -2


# ---- full account summary ----


def test_summarize_account():
    trades = [
        T("ES", "BUY", 2, D("5180")),
        T("ES", "SELL", 1, D("5190")),  # realize +500
        T("CL", "SELL", 1, D("79.00")),
        T("CL", "BUY", 1, D("78.00")),  # closed, realize +1000
    ]
    s = summarize_account(D("100000"), trades, CONTRACTS)
    assert [p.symbol for p in s.positions] == ["ES"]  # closed CL hidden
    pos = s.positions[0]
    assert pos.net_quantity == 1
    assert pos.unrealized_pnl == D("1000.00")  # (5200-5180) x 1 x 50
    assert s.realized_pnl == D("1500.00")
    assert s.unrealized_pnl == D("1000.00")
    assert s.total_pnl == D("2500.00")
    assert s.equity == D("102500.00")
    assert s.margin_required == D("12000.00")
    assert s.excess_margin == D("90500.00")
    assert s.margin_utilization_pct == D("11.71")


def test_summarize_empty_account():
    s = summarize_account(D("50000"), [], CONTRACTS)
    assert s.positions == []
    assert s.equity == D("50000.00")
    assert s.margin_utilization_pct == D("0.00")


@pytest.mark.parametrize("last,expected_util", [(D("5200"), D("11.82")), (D("4000"), D("28.92"))])
def test_price_move_changes_utilization(last, expected_util):
    es = C("ES", "E-mini", D("50"), D("12000"), last)
    trades = [T("ES", "BUY", 1, D("5180")), T("ES", "BUY", 1, D("5180")), T("ES", "SELL", 1, D("5190"))]
    s = summarize_account(D("100000"), trades, {"ES": es})
    assert s.margin_utilization_pct == expected_util
