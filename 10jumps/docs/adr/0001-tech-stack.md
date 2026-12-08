# ADR-0001: Tech stack

- Status: Accepted
- Date: 2026-12-07
- Deciders: shreyas.battula (project owner, per git user; confirm)

## Context

The Futures Position & Margin Monitor already exists as a brownfield Python web app: about 2,000 lines of domain code (positions, trades, margin, P&L, roles), feature tests, a GitHub Actions CI workflow, and a domain ontology. It is a local demo with synthetic data only. The stack is fixed by the existing code, and 10Jumps adopts it rather than replacing it.

## Decision

10Jumps records the following stack:

- Stacks: `web` — FastAPI v0.115.6 (server-rendered Jinja2 pages plus JSON routers), Python 3.11+, SQLAlchemy 2.0.36 on SQLite
- Package manager / Build / Test / Lint / Format: uv + requirements.txt / no separate build step / pytest 8.3.4 (pytest-cov) / ruff 0.8.4 (rules E, F, I, B, UP) / ruff format not configured
- Integrations: git (PRs not used by the harness) / GitHub Actions CI (lint, then pytest with coverage on `app/`)

## Alternatives considered

- Split SPA frontend (React/Vue) plus separate API: rejected because the existing app is server-rendered and no frontend build exists.
- PostgreSQL: rejected for now because the code targets a local SQLite demo via `DATABASE_URL`; the switch remains possible through configuration.
- Playwright/Cypress E2E: deferred because the user chose no browser E2E; HTTP-level tests run through the FastAPI TestClient.

## Consequences

- Positive: no migration cost; existing tests and CI are reused as the evidence baseline.
- Negative: SQLite and a demo session secret (`SESSION_SECRET` default) are not production-grade; the stack has no `<framework>-patterns` skill yet, so commands and architecture inference are generic.
- Reversible? Yes for the database (SQLAlchemy plus `DATABASE_URL`). Moving the web framework would be a larger change.
