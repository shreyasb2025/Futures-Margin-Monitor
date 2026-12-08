# ADR-0002: System architecture (as built)

- Status: Accepted (user-confirmed dimensions); dimensions marked "derived" were read from the repo and not contested
- Date: 2026-12-07
- Deciders: project owner

## Context

Brownfield FastAPI demo app (see ADR-0001 for the stack). This ADR records the existing high-level architecture across six dimensions. It does not describe components, tables, or endpoints.

## Decision

- Runtime & delivery (derived): a single local `uvicorn app.main:app` process on a developer machine. CI runs on GitHub Actions `ubuntu-latest` with a uv-managed venv. No container or cloud deployment.
- State & data (user-confirmed): SQLAlchemy 2.0 on SQLite, default `sqlite:///./margin_monitor.db`, overridable via `DATABASE_URL`. The database is auto-created and seeded on first start.
- Interfaces & contracts (derived): server-rendered HTML pages plus JSON routers for accounts, auth and contracts. No outbound API consumption.
- Execution model (derived): synchronous request/response only. No queues, workers or scheduled jobs; async patterns are not applicable.
- Trust & access (user-confirmed): server-side session cookies (SessionMiddleware), passlib/bcrypt password hashing, role checks distinguishing trader from risk manager. `SESSION_SECRET` is read from the environment with a dev-only fallback value in code.
- Operability (user-confirmed defaults): FastAPI default error responses and stdlib logging. No metrics, tracing or retry layer.

## Alternatives considered

None were evaluated; this records the existing system.

## Consequences

- Simple to run and test locally; SQLite and in-process sessions do not support multi-process or multi-host scaling without change.
- Switching datastore is mostly a `DATABASE_URL` change, but no migration tooling was identified.
- The dev-only session-secret fallback must not be used outside a local demo.
- Limited observability: failures are diagnosed from logs only.

## Flagged gaps

- No schema migration tooling found (schema is auto-created).
- Dev-only `SESSION_SECRET` fallback exists in code.
- No typecheck configured; no `fastapi-patterns` skill in the harness.
- No Dockerfile or deployment manifest.
