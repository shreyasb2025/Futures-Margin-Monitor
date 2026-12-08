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

The app refuses to start without a session secret. Set one first:

```
export SESSION_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
uv run --no-project uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 and sign in with one of the demo users (password `demo1234`, local use only):
`trader_a`, `trader_b`, `risk_mgr`.

The SQLite database (`margin_monitor.db`) is created and seeded on first start.
The seed users have the synthetic emails `trader_a@example.org`, `trader_b@example.org` and
`risk_mgr@example.org`; a reset restores them.

An existing `margin_monitor.db` from an earlier version gains the `users.email` column (and its unique
index) on the next start, and the seed users get their seed emails. To return to a clean seed instead,
stop the app and delete the file; it is recreated on the next start.

## API

Profile of the signed-in user (session cookie required, otherwise 401):

- `GET /api/auth/me` returns `id`, `username`, `role`, `account_id` and `email` (a string, or `null` when not set).
- `PATCH /api/auth/me` with body `{"email": "name@example.org"}` sets the email, or `{"email": null}` clears it.
  Surrounding whitespace is removed; at most 254 characters. Errors: 400 `EMPTY_BODY` (missing, empty or
  non-object body), 400 `VALIDATION_ERROR` (unknown fields, or `INVALID_EMAIL` in `details`),
  409 `EMAIL_CONFLICT` (email used by another user), 503 `SERVICE_UNAVAILABLE` (database unreachable).

The full API is listed at http://127.0.0.1:8000/docs.

## Edit profile

Signed-in users open **Edit Profile** in the nav bar (`/profile/edit`) to change or clear their own email.
Username and role are shown read-only. The nav bar shows the email next to the username when one is set.

## Domain ontology

Business terms (positions, P&L, margin, roles) are defined in [`ontology/`](ontology/README.md).

## Test

```
uv run --no-project pytest
uv run --no-project ruff check .
```
