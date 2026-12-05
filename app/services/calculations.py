"""All P&L and margin business rules live here (spec section 6).

Functions are pure: they take plain values / simple objects and return Decimals,
so they can be unit tested without a database.

Terms in the docstrings (mm:...) refer to the domain ontology in
ontology/margin-monitor.ttl; ontology/mapping.json maps them back to this code.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

ZERO = Decimal("0")
CENT = Decimal("0.01")


class TradeLike(Protocol):
    symbol: str
    side: str
    quantity: int
    price: Decimal


class ContractLike(Protocol):
    symbol: str
    name: str
    multiplier: Decimal
    initial_margin: Decimal
    last_price: Decimal


@dataclass
class PositionState:
    """Running state for one account/symbol, built with average-cost matching.

    Ontology: mm:Position (mm:netQuantity, mm:averageEntryPrice), mm:AverageCostMatching.
    """

    symbol: str
    net_quantity: int = 0
    average_entry_price: Decimal = ZERO
    realized_pnl: Decimal = ZERO

    def apply(self, side: str, quantity: int, price: Decimal, multiplier: Decimal) -> Decimal:
        """Apply one fill. Returns the realized P&L produced by this fill."""
        signed = quantity if side == "BUY" else -quantity
        price = Decimal(price)
        realized = ZERO

        if self.net_quantity == 0 or (self.net_quantity > 0) == (signed > 0):
            # Opening or adding to a position: blend the average price.
            old_abs = abs(self.net_quantity)
            new_abs = old_abs + quantity
            self.average_entry_price = (
                self.average_entry_price * old_abs + price * quantity
            ) / new_abs
            self.net_quantity += signed
        else:
            # Reducing, closing or flipping the position.
            closed = min(quantity, abs(self.net_quantity))
            realized = realized_pnl(
                entry_price=self.average_entry_price,
                exit_price=price,
                closed_quantity=closed,
                multiplier=multiplier,
                is_long=self.net_quantity > 0,
            )
            self.realized_pnl += realized
            self.net_quantity += signed
            if self.net_quantity == 0:
                self.average_entry_price = ZERO
            elif quantity > closed:
                # Flipped through zero: the remainder opens a new position at this price.
                self.average_entry_price = price
        return realized


@dataclass
class PositionRow:
    symbol: str
    name: str
    net_quantity: int
    average_entry_price: Decimal
    last_price: Decimal
    multiplier: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    margin_required: Decimal

    @property
    def side(self) -> str:
        return "LONG" if self.net_quantity > 0 else "SHORT"


@dataclass
class AccountSummary:
    cash_balance: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    total_pnl: Decimal
    equity: Decimal
    margin_required: Decimal
    excess_margin: Decimal
    margin_utilization_pct: Decimal | None
    positions: list[PositionRow] = field(default_factory=list)


def unrealized_pnl(
    last_price: Decimal, average_entry_price: Decimal, net_quantity: int, multiplier: Decimal
) -> Decimal:
    """(last_price - average_entry_price) x net_quantity x multiplier

    Ontology: mm:UnrealizedPnL
    """
    return (Decimal(last_price) - Decimal(average_entry_price)) * net_quantity * Decimal(multiplier)


def realized_pnl(
    entry_price: Decimal,
    exit_price: Decimal,
    closed_quantity: int,
    multiplier: Decimal,
    is_long: bool,
) -> Decimal:
    """(exit - entry) x closed_qty x multiplier for longs; sign flipped for shorts.

    Ontology: mm:RealizedPnL
    """
    pnl = (Decimal(exit_price) - Decimal(entry_price)) * closed_quantity * Decimal(multiplier)
    return pnl if is_long else -pnl


def margin_required(net_quantity: int, initial_margin: Decimal) -> Decimal:
    """abs(net_quantity) x initial_margin

    Ontology: mm:MarginRequirement
    """
    return abs(net_quantity) * Decimal(initial_margin)


def account_equity(cash_balance: Decimal, realized: Decimal, unrealized: Decimal) -> Decimal:
    """cash balance + realized P&L + unrealized P&L

    Ontology: mm:AccountEquity
    """
    return Decimal(cash_balance) + realized + unrealized


def excess_margin(equity: Decimal, total_margin_required: Decimal) -> Decimal:
    """equity - total margin required (negative means a deficit)

    Ontology: mm:ExcessMargin
    """
    return equity - total_margin_required


def margin_utilization_pct(total_margin_required: Decimal, equity: Decimal) -> Decimal | None:
    """total margin required / equity x 100. None when equity is not positive.

    Ontology: mm:MarginUtilization
    """
    if equity <= 0:
        return None
    return total_margin_required / equity * 100


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def build_positions(
    trades: Iterable[TradeLike], multipliers: Mapping[str, Decimal]
) -> dict[str, PositionState]:
    """Replay trades (oldest first) into per-symbol position states."""
    states: dict[str, PositionState] = {}
    for t in trades:
        state = states.setdefault(t.symbol, PositionState(symbol=t.symbol))
        state.apply(t.side, t.quantity, t.price, multipliers[t.symbol])
    return states


def summarize_account(
    cash_balance: Decimal,
    trades: Iterable[TradeLike],
    contracts: Mapping[str, ContractLike],
) -> AccountSummary:
    """Full account summary. `trades` must be in execution order (oldest first).

    Ontology: mm:AccountRealizedPnL, mm:AccountUnrealizedPnL, mm:TotalPnL,
    mm:TotalMarginRequirement, mm:AccountEquity, mm:ExcessMargin, mm:MarginUtilization.
    """
    states = build_positions(trades, {s: c.multiplier for s, c in contracts.items()})

    rows: list[PositionRow] = []
    total_realized = ZERO
    total_unrealized = ZERO
    total_margin = ZERO
    for symbol, state in sorted(states.items()):
        total_realized += state.realized_pnl
        if state.net_quantity == 0:
            continue
        c = contracts[symbol]
        upnl = unrealized_pnl(c.last_price, state.average_entry_price, state.net_quantity, c.multiplier)
        mreq = margin_required(state.net_quantity, c.initial_margin)
        total_unrealized += upnl
        total_margin += mreq
        rows.append(
            PositionRow(
                symbol=symbol,
                name=c.name,
                net_quantity=state.net_quantity,
                average_entry_price=state.average_entry_price,
                last_price=Decimal(c.last_price),
                multiplier=Decimal(c.multiplier),
                unrealized_pnl=money(upnl),
                realized_pnl=money(state.realized_pnl),
                margin_required=money(mreq),
            )
        )

    equity = account_equity(cash_balance, total_realized, total_unrealized)
    util = margin_utilization_pct(total_margin, equity)
    return AccountSummary(
        cash_balance=money(cash_balance),
        realized_pnl=money(total_realized),
        unrealized_pnl=money(total_unrealized),
        total_pnl=money(total_realized + total_unrealized),
        equity=money(equity),
        margin_required=money(total_margin),
        excess_margin=money(excess_margin(equity, total_margin)),
        margin_utilization_pct=util.quantize(CENT, rounding=ROUND_HALF_UP) if util is not None else None,
        positions=rows,
    )
