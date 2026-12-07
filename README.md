# Futures Position & Margin Monitor

A small demo web app that shows a futures trader's positions, trades, P&L and margin in one place.
All data is synthetic. Not affiliated with any exchange.

## Install

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```
uv venv
uv pip install -r requirements.txt
```

## Run

```
uv run --no-project uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 and sign in with one of the demo users (password `demo1234`, local use only):
`trader_a`, `trader_b`, `risk_mgr`.

The SQLite database (`margin_monitor.db`) is created and seeded on first start.

## Domain ontology

Business terms (positions, P&L, margin, roles) are defined in [`ontology/`](ontology/README.md).

## Test

```
uv run --no-project pytest
uv run --no-project ruff check .
```
