# PLAN — WP-01: Add optional email to users

- Slice: vertical   · Wave: unassigned   · Depends on: none
- Stacks: web (python 3.11 · FastAPI · SQLAlchemy 2.0 on SQLite · Jinja2/HTMX · pytest · ruff)
- Upstream bundle: 10jumps/docs/build/bundle.json @ 669b8e095c58
- Trace: FR FR-1 · NFR none · stories 1 (EPIC-1/AISDLCDEMO-1) · artifacts a1, a2, a3, a4, a5, a6, a7
- Mode: extend (brownfield; `mode` is not set in state.json, inferred from the existing code base)
- Affected modules: `models` @ `app/models.py`, `app-core` @ `app/database.py`, `app/main.py`, `api-routers` @ `app/routers/auth.py`, `page-routes` @ `app/routers/pages.py`, `seed` @ `app/seed.py`, `ontology` @ `ontology/`, `tests` @ `tests/`
- Integration strategy: extend in place. The `User` model gains a column, `GET /api/auth/me` gains a key, `base.html` gains one nav element and a link. A new service module (`app/services/profile.py`) holds email validation and the update, shared by the new `PATCH /api/auth/me` and the new edit-profile page, following the existing pattern where the JSON API and the HTMX page routes both call one service (`app/services/portfolio.py`).
- Constraints (4: 1 P0, 3 P1):
  - C-5 (P0) role rules: no change to roles or `app/services/auth.py`. Profile reads and writes act only on the session user (`require_api_user` / `require_page_user`); no client-supplied id is read. Verified by WP-01-TC-11, -27, -29.
  - C-3 (P1) demo password local-only: `DEMO_PASSWORD` and its comment in `app/seed.py` stay as they are; only emails are added to the `USERS` tuples.
  - C-4 (P1) synthetic data only: seed emails use the reserved `example.org` domain; test emails likewise.
  - C-11 (P1) ontology consistency: new term `mm:email` in `ontology/margin-monitor.ttl` and an `email` entry in `ontology/mapping.json` (column, api_fields, endpoint, ui_label); `tests/test_ontology.py` must stay green.
- Spec defects: SD-01..SD-05 in `10jumps/docs/spec-defects/WP-01.json`, all with recorded assumptions (see § 6).

## 1. Architecture Decisions

### Upstream design decisions

- a1 — Email Uniqueness Constraint ADR (ADR-001, Accepted): `email` is nullable with a UNIQUE constraint; multiple NULLs allowed; seed emails distinct; duplicate -> 409. Conflicts with a2 on uniqueness; resolved per SD-01 (follow a1).
- a2 — Users Table Schema Migration Design: nullable `email VARCHAR(255)`, no default, NULL means "not set"; seed updates keyed by username and kept separate from the schema change. Its migration-tool assumption does not hold here (SD-02); its "no unique constraint" line is superseded by a1 (SD-01).
- a3 — User API Endpoint Specification: `GET /api/auth/me` returns `username`, `role`, `account_id`, `email` (string or null); new `PATCH /api/auth/me` with `{email}` (string or null; null clears), trim before validation, max 254, `additionalProperties: false`, `minProperties: 1`, errors 400 `VALIDATION_ERROR`/`INVALID_EMAIL`/`EMPTY_BODY` and 503 `SERVICE_UNAVAILABLE`. Governs the PATCH contract (SD-03).
- a4 — User API Component Design: identity only from the server session; server-side format validation before any write; existing auth middleware unchanged; reuse existing libraries (no new dependency for validation); adapt file layout to the repository.
- a5 — Frontend UI Component Design: nav bar renders email only when non-empty, plus an "Edit Profile" link to `/profile/edit`; edit-profile page with read-only username/role, editable email, success/error banner, Save and Cancel; empty input clears the email. Its SPA/store assumption is mapped to Jinja2/HTMX (SD-04).
- a6 — Edit-Profile Page UI Wireframe: layout, labels ("Edit Profile", "Email Address", "Save Changes", "Cancel", "Your profile has been updated.") and banner states. Not machine-checked; reviewed at Plan Approval.
- a7 — Email Read & Update Sequence Diagram: read path and write path through the session user; status codes superseded by a3 (SD-03); route name `/edit-profile` superseded by a5/a6 `/profile/edit` (SD-04).
- HLD Security and Compliance: both endpoints stay behind existing authentication; server-side email validation; email not logged in plaintext (this app has no application logging, so nothing is logged).
- HLD Non-Goals: no email verification, no password reset, no change to session handling or the role model.
- ADR-0001 (project tech stack) and ADR-0002 (system architecture) in `10jumps/docs/adr/` stand unchanged.

### ADR-1: Deliver the schema change without a migration tool · Accepted · 2026-12-08 · impl-planning-agent (pending Plan Approval)

**Context**: a2 and the HLD assume a versioned migration tool. The app has none: `app/database.py` `init_db()` runs `Base.metadata.create_all`, which creates missing tables but never alters an existing one. A developer's existing `margin_monitor.db` would start failing on every query that selects `users.email` once the model gains the column. `seed_if_empty` only seeds an empty database, so existing databases would also never get the seed emails (SD-02).

**Decision**: Add an idempotent additive step `ensure_user_email_column(bind) -> bool` in `app/database.py`, called by `init_db()` after `create_all`. When `users.email` is missing it: (1) runs the a1 duplicate check (trivially empty for a new column, kept so the step is safe to re-run on partially upgraded files), (2) `ALTER TABLE users ADD COLUMN email VARCHAR(255)`, (3) `CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email ON users (email)`, and returns `True`. `init_db()` returns that flag; `app/main.py` lifespan calls `seed.backfill_seed_emails(db)` only when it is `True`, so emails a user cleared are never re-filled on later restarts. Fresh databases get the column and index from the model through `create_all`.

**Alternatives considered**:
- Add Alembic: new runtime dependency and tooling for one nullable column in a local demo; contradicts the HLD statement that no new tooling is introduced.
- `create_all` only and tell developers to delete `margin_monitor.db`: silent startup failure for anyone who skips the note.

**Consequences**:
- Positive: existing local databases upgrade on next start; no new dependency; tests (in-memory DB) take the `create_all` path and also exercise the upgrade path directly (WP-01-TC-06).
- Negative: no down script (a2 §3.3); rollback is deleting the SQLite file, acceptable because all data is synthetic (C-4). Reversible mechanically: the helper can be removed once the column exists everywhere.

### ADR-2: Email uniqueness enforced by a unique index, NULLs allowed · Accepted · 2026-12-08 · impl-planning-agent (pending Plan Approval)

**Context**: a1 (approved ADR) mandates a UNIQUE constraint; a2 (approved schema) says no unique constraint initially. The plan must pick one (SD-01). a1 is the artifact written specifically to settle the HLD open question, and a2 itself defers uniqueness to "a future migration".

**Decision**: `User.email` is `String(255)`, `nullable=True`, no default, with `Index("uq_users_email", "email", unique=True)` in `__table_args__`. SQLite allows many NULLs under a unique index, so no partial index is needed. `app/services/profile.py` converts `sqlalchemy.exc.IntegrityError` on update into `EmailConflictError`; the API returns 409 `{"error": "EMAIL_CONFLICT", "message": ...}` and the page shows an error banner. No case folding (a1 rejected `email_normalized`); only leading/trailing whitespace is stripped (a3).

**Alternatives considered**:
- Follow a2 (no constraint): a1 shows application-only checks race; rejected by the approved ADR.
- Case-insensitive uniqueness: not required; a1 explicitly defers it.

**Consequences**:
- Positive: integrity guaranteed at the storage layer; seed emails must be distinct (they are).
- Negative: one more error path (409) not declared in a3 (SD-03). Reversible by dropping the index; data written under it stays valid.

### ADR-3: Validate email with a standard-library rule, no new dependency · Accepted · 2026-12-08 · impl-planning-agent (pending Plan Approval)

**Context**: a3/a4 require server-side RFC 5321 format validation, max 254 characters. Pydantic's `EmailStr` needs the `email-validator` package, which is not in `requirements.txt`; a4 says not to add a dependency solely for this rule.

**Decision**: `app/services/profile.py` exposes `normalize_email(value) -> str | None`: `None` passes through (clear); non-strings raise `ProfileValidationError`; strings are stripped, then must be 1..254 characters and match one compiled pattern — a dot-atom local part of at most 64 characters, `@`, and a domain of dot-separated labels (letters, digits, hyphen; no leading/trailing hyphen) with at least one dot. No whitespace, quotes, `<` or `>` are accepted, so stored values are safe to render.

**Alternatives considered**:
- `pydantic.EmailStr` + `email-validator`: new runtime dependency and config-drift work for one rule.

**Consequences**:
- Positive: pure function, unit-testable, no dependency change, no `preflight:` change.
- Negative: rejects rare legal forms (quoted local parts, IP-literal domains). Mechanically reversible by swapping the function body.

### ADR-4: PATCH /api/auth/me body handling and error contract · Accepted · 2026-12-08 · impl-planning-agent (pending Plan Approval)

**Context**: a3 needs 400 with its own envelopes for empty/non-object bodies, unknown fields and bad emails, while FastAPI's default body validation answers 422 with `{"detail": [...]}`. a4 keeps the existing auth dependency unchanged, whose 401 body is `{"detail": "Not authenticated"}`; a3 shows a different 401 body (SD-03). a3 also declares 503 when the database is unreachable, but the session user is loaded inside `require_api_user` before any handler code runs.

**Decision**: The PATCH handler is `async def`, reads `await request.body()` itself, and applies a3 rules in order: missing/empty/invalid JSON/non-object/`{}` -> 400 `EMPTY_BODY` (`details: []`); keys other than `email` -> 400 `VALIDATION_ERROR` (`details: []`, message names the keys); bad email -> 400 `VALIDATION_ERROR` with `details: [{field: "email", code: "INVALID_EMAIL", message}]`. The database write runs through `starlette.concurrency.run_in_threadpool` so the sync session does not block the event loop. Each `/me` handler calls a private `_require_me(request, db)` in `app/routers/auth.py` (wraps `require_api_user`) rather than declaring it as a FastAPI dependency: a dependency cannot emit the 503 body without an app-wide exception handler, which this ADR rules out. Each handler maps `sqlalchemy.exc.OperationalError` to 503 `{"error": "SERVICE_UNAVAILABLE", "message": ...}`; the PATCH write path does the same. (Triaged AF-02; decision D-07.) 401 keeps the existing body. No app-wide exception handler is added, so other routes are unaffected.

**Alternatives considered**:
- Pydantic body model with `extra="forbid"` and a global `RequestValidationError` handler: changes the 422 shape for every existing route (surgical-changes rule).
- Change the 401 body to a3's `UNAUTHENTICATED` envelope: modifies `app/services/auth.py`, which a4 keeps unchanged, and every existing 401 test.

**Consequences**:
- Positive: exact a3 bodies for the new endpoint; zero behaviour change elsewhere.
- Negative: one handler parses JSON by hand. Mechanically reversible.

### ADR-5: Edit-profile page as a server-rendered HTMX page sharing the profile service · Accepted · 2026-12-08 · impl-planning-agent (pending Plan Approval)

**Context**: a5 describes an SPA whose page calls `PATCH /api/auth/me` from a client store. This app renders Jinja2 templates and uses HTMX forms that post to page routes in `app/routers/pages.py`; there is no client store and no JSON-encoding extension for HTMX. The harness has no browser e2e runner (SD-04).

**Decision**: `GET /profile/edit` renders `profile.html` (extends `base.html`, includes `_profile_form.html`). The form has `hx-post="/profile/edit" hx-target="#profile-panel" hx-swap="outerHTML" hx-disabled-elt="find button"` plus `method="post" action="/profile/edit"` as a no-JS fallback. `POST /profile/edit` converts an empty value to `None` (a5 §5.7), calls `profile.update_email`, and returns the partial with the a6 banner; on success it also emits `<span id="nav-email" hx-swap-oob="true">` so the nav updates without reload. Without `HX-Request` it returns the full page. Both routes use the existing `require_page_user`, so anonymous users are redirected to `/login`. Cancel links to `/` (a5).

**Alternatives considered**:
- Small vanilla-JS `fetch` to `PATCH /api/auth/me`: new client-side script that only a browser runner could test.
- HTMX `json-enc` extension: second CDN script (C-12 already flags CDN reliance).

**Consequences**:
- Positive: matches existing page patterns; every server response is testable with `TestClient`; one validation path for API and page.
- Negative: adds page route `POST /profile/edit`, not declared in a3 (SD-04); the 5-second banner auto-dismiss in a6 needs client script and is carried forward (R-03). Mechanically reversible.

### ADR-6: Scope of edit-profile and email uniqueness for WP-01 · Accepted · 2026-12-08 · impl-planning-agent (pending Plan Approval)

**Context**: FR-1-AC-8 is the bare phrase "Edit-profile page" and uniqueness was an HLD open question; the caller asked for explicit scope rather than invention (SD-05).

**Decision**: In scope: the edit-profile page and `PATCH /api/auth/me` for the signed-in user's own email only (a3, a5, a6, HLD Goals); the unique index and 409 path (a1). Out of scope: editing username, password, role or account; a risk manager editing another user's email (a5 §8); email verification and password reset (HLD Non-Goals); telemetry logging from a4 §9 (no logging utility exists, C-10); the a6 banner auto-dismiss. No new ontology permission is added: editing one's own profile is available to every signed-in user and the role model is unchanged (C-5, HLD Non-Goals).

**Consequences**:
- Positive: every in-scope item traces to an approved artifact; nothing is invented beyond SD assumptions.
- Negative: carry-forward items R-03 and R-04 remain open. Reversible: scope additions are new WPs.

## 2. File and Module Plan

| ID   | Action | Path                              | Upstream                  | Reason |
|------|--------|-----------------------------------|---------------------------|--------|
| F-01 | modify | app/models.py                     | a1, a2, FR-1              | `User.email: Mapped[str \| None]` `String(255)` nullable; `Index("uq_users_email", "email", unique=True)` |
| F-02 | modify | app/database.py                   | a1, a2, FR-1              | `ensure_user_email_column(bind) -> bool`; `init_db()` calls it after `create_all` and returns its flag (ADR-1) |
| F-03 | modify | app/main.py                       | a2                        | lifespan: call `backfill_seed_emails` when `init_db()` reports the column was just added (wires F-02 and F-05) |
| F-04 | modify | app/schemas.py                    | a3, FR-1                  | `UserOut.email: str \| None = None`; new `ProfileUpdateIn` (`email: str \| None`, `extra="forbid"`) documenting the PATCH body for OpenAPI and the ontology mapping |
| F-05 | modify | app/seed.py                       | a1, a2, FR-1              | `USERS` tuples gain emails `trader_a@example.org`, `trader_b@example.org`, `risk_mgr@example.org`; `reset_database` sets them; new `backfill_seed_emails(db)` (UPDATE by username where email IS NULL) |
| F-06 | create | app/services/profile.py           | a1, a3, a4, FR-1          | `ProfileValidationError`, `EmailConflictError`, `normalize_email`, `update_email(db, user, email)` (ADR-2, ADR-3) |
| F-07 | modify | app/routers/auth.py               | a3, a4, a7, FR-1          | `_require_me` (503 wrapper); `GET /api/auth/me` via `_require_me`; new `PATCH /api/auth/me` (ADR-4); consumes F-06 |
| F-08 | modify | app/routers/pages.py              | a5, a6, a7, FR-1          | `GET /profile/edit`, `POST /profile/edit` (ADR-5); consumes F-06, renders F-09 / F-10 |
| F-09 | create | app/templates/profile.html        | a5, a6                    | full edit-profile page, extends `base.html`, includes F-10 |
| F-10 | create | app/templates/_profile_form.html  | a5, a6                    | `#profile-panel`: heading, banner, read-only username/role, email input, Save Changes, Cancel; OOB nav-email on success |
| F-11 | modify | app/templates/base.html           | a5, a6, FR-1              | nav: `<span id="nav-email" class="email">` after username when email is set; "Edit Profile" link to `/profile/edit` |
| F-12 | modify | app/static/style.css              | a6                        | `.topnav .email`, `.banner.success`, `.banner.error`, `.profile-form` styles |
| F-13 | modify | ontology/margin-monitor.ttl       | FR-1                      | `mm:email` `owl:DatatypeProperty`, `owl:FunctionalProperty`, label, definition, domain `mm:User`, range `xsd:string` (C-11) |
| F-14 | modify | ontology/mapping.json             | FR-1                      | term `email`: column `users.email`, api_fields `UserOut.email`, `ProfileUpdateIn.email`, endpoints `GET /api/auth/me`, `PATCH /api/auth/me`, ui_label `Email Address` (C-11) |
| F-15 | create | tests/test_profile.py             | FR-1, a1–a7               | behavioural tests WP-01-TC-01..30 plus unit tests for `normalize_email` and `ensure_user_email_column` (leaf; collected by pytest) |
| F-16 | modify | README.md                         | —                         | API section for `GET`/`PATCH /api/auth/me`, edit-profile page, seed emails, in-place upgrade of an existing `margin_monitor.db` |

Wiring check: F-06 is consumed by F-07 and F-08 (both `modify`). F-09 and F-10 are rendered by F-08 (`modify`); F-10 is included by F-09. F-02's new function is called from `init_db()` in the same file and its result is consumed by F-03. F-05's new `backfill_seed_emails` is consumed by F-03. Routers are already registered in `app/main.py` (`app.include_router(auth.router)` / `pages.router`), so no new router registration is needed. F-15 is a leaf test module. No new dependency, environment variable, service or port: `requirements.txt`, `10jumps/docs/config/project-commands.yaml` and `10jumps/docs/config/stack-smoke.md` stay unchanged.

Unchanged on purpose: `app/services/auth.py` (C-5, a4 §6/§8), `tests/test_auth.py`, `tests/test_api.py`, `tests/test_ontology.py` (they must keep passing as written), `requirements.txt`.

## 3. Module Hierarchy

```
app/main.py  (lifespan)
├── app/database.py
│   ├── init_db() -> bool                         in: engine · out: True when users.email was just added
│   └── ensure_user_email_column(bind) -> bool    in: Engine/Connection · out: added? · raises RuntimeError on duplicate non-null emails
├── app/seed.py
│   ├── USERS: (id, username, role, account_id, email)
│   ├── reset_database(db)                        sets seed emails
│   └── backfill_seed_emails(db) -> int           UPDATE users SET email=:e WHERE username=:u AND email IS NULL · out: rows updated
├── app/routers/auth.py   prefix /api/auth
│   ├── _require_me(request, db) -> User          wraps require_api_user; OperationalError -> 503 SERVICE_UNAVAILABLE
│   ├── GET  /me   -> UserOut {id, username, role, account_id, email}
│   └── PATCH /me  body {email: str|null} -> 200 UserOut | 400 EMPTY_BODY/VALIDATION_ERROR | 401 | 409 EMAIL_CONFLICT | 503
├── app/routers/pages.py
│   ├── GET  /profile/edit  (require_page_user) -> profile.html
│   └── POST /profile/edit  form email (require_page_user) -> _profile_form.html (+ OOB #nav-email) | profile.html without HX-Request
└── app/services/profile.py   (new; no FastAPI imports)
    ├── class ProfileValidationError(ValueError)   .field="email", .code="INVALID_EMAIL", .message
    ├── class EmailConflictError(Exception)
    ├── normalize_email(value: object) -> str | None   pure; strip, length 1..254, pattern
    └── update_email(db, user, value) -> User          normalize -> assign -> commit -> refresh; IntegrityError -> rollback + EmailConflictError; OperationalError propagates

app/templates/base.html          nav: username · role · #nav-email (when set) · Edit Profile link · Logout
app/templates/profile.html       extends base; title "Edit Profile"; includes _profile_form.html
app/templates/_profile_form.html #profile-panel; ctx: user, form_email, status ('idle'|'success'|'error'), error_message
```

Component mapping to the design: a4 "User API" = `app/routers/auth.py` + `app/services/profile.py` (a4's handler/validation/repository split collapses into the existing router + service layout, per a4 §3 note). a5 "Frontend UI" = `base.html` + `profile.html` + `_profile_form.html` + `app/routers/pages.py` page routes (server-rendered equivalent of a5's store/page, SD-04). a2 "Database Migration" = `ensure_user_email_column` + `backfill_seed_emails` (SD-02).

## 4. State and Data Management

- Table `users` (a2 — Users Table Schema Migration Design, a1 — Email Uniqueness Constraint ADR): new column `email VARCHAR(255) NULL`, no default; unique index `uq_users_email` on `email` (NULLs not compared). No other table changes; no new tables.
- Ownership: the row is written only through `app/services/profile.update_email` (runtime) and `app/seed.py` (seed/reset/backfill). The acting user is always the session user (`request.session["user_id"]` via `require_api_user` / `require_page_user`); no route accepts a user id for this feature (C-5, a4).
- Transactions: `update_email` assigns, commits, and refreshes in one session from `get_db`; on `IntegrityError` it rolls back before raising `EmailConflictError`, leaving the stored value unchanged.
- Upgrade path (ADR-1): `create_all` (fresh DB) or `ensure_user_email_column` (existing DB) -> `seed_if_empty` (empty DB) or `backfill_seed_emails` (just-upgraded DB). The backfill runs only on the start that adds the column.
- Seed data (C-3, C-4): synthetic emails on `example.org`, distinct per user (a1). `DEMO_PASSWORD` unchanged. `/api/admin/reset` and `/admin/reset` restore seed emails through `reset_database`.
- Ontology (C-11): `mm:email` is a stored datatype property of `mm:User`; `mapping.json` points it at `users.email`, `UserOut.email`, `ProfileUpdateIn.email`, both `/api/auth/me` methods, and the on-screen label `Email Address`.
- Personal data: email is not logged (the app has no application logger) and is shown only to its owner (nav and edit page render the session user only).

## 5. Task Breakdown

| #    | Title                                                                 | Complexity | [P] | Predecessors     | Files                  | Trace |
|------|-----------------------------------------------------------------------|------------|-----|------------------|------------------------|-------|
| T-01 | User.email column, unique index and in-place upgrade step             | M          |     | —                | F-01, F-02, F-15       | FR-1, a1, a2, FR-1-AC-1, FR-1-AC-4; TCs WP-01-TC-01, -06 |
| T-02 | Seed emails, backfill on upgrade, lifespan wiring                     | S          |     | T-01             | F-05, F-03, F-15       | FR-1, a1, a2, FR-1-AC-7; TCs WP-01-TC-06, -15, -16 |
| T-03 | Profile service: email normalisation, update, conflict mapping        | M          |     | T-01             | F-06, F-15             | FR-1, a1, a3, a4, FR-1-AC-4, FR-1-AC-8 (unit tests for `normalize_email`) |
| T-04 | `GET` and `PATCH /api/auth/me` with a3 contract                       | M          |     | T-02, T-03       | F-04, F-07, F-15       | FR-1, a3, a4, a7, FR-1-AC-2, FR-1-AC-4, FR-1-AC-5, FR-1-AC-8; TCs WP-01-TC-02, -03, -05, -07..-12, -22..-30 |
| T-05 | Nav bar email and Edit Profile link                                   | S          |     | T-02             | F-11, F-12, F-15       | FR-1, a5, a6, FR-1-AC-3, FR-1-AC-6; TCs WP-01-TC-04, -13, -14 |
| T-06 | Edit-profile page (`GET`/`POST /profile/edit`, templates, OOB nav)    | M          |     | T-03, T-05       | F-08, F-09, F-10, F-12, F-15 | FR-1, a5, a6, a7, FR-1-AC-8; TCs WP-01-TC-17..-21 |
| T-07 | Ontology term `mm:email` and mapping entry                            | S          |     | T-04, T-06       | F-13, F-14             | FR-1, C-11; `tests/test_ontology.py` green |
| T-08 | docs(readme): profile API, edit-profile page, seed emails, DB upgrade | S          | [P] | —                | F-16                   | FR-1, a3, a5 (doc trigger T2) |

Task notes (binding for the implementation agent):

- **T-01** Extend `class User` in `app/models.py` (keep the `Ontology: mm:User` docstring). In `app/database.py` add `ensure_user_email_column(bind) -> bool` using `sqlalchemy.inspect(bind).get_columns("users")`; when `email` is absent run, in one transaction and in this order: `ALTER TABLE users ADD COLUMN email VARCHAR(255)`, then the a1 duplicate check (the column cannot be queried before it exists; duplicates raise `RuntimeError` and roll the transaction back), then `CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email ON users (email)`; return `True`, else `False`. A database that already has the column but no index (hand-edited) is reported as upgraded and gets no index. (Triaged AF-01: PLAN order corrected to match the implementation.) `init_db()` returns the flag. Tests in F-15: TC-01 (inspect columns via `Base.metadata` / `inspect(engine)` + login), TC-06 (build an old-schema SQLite file under `tmp_path`, run the step twice). Run `uv run --no-project pytest` and `uv run --no-project ruff check .`.
- **T-02** Change `USERS` to 5-tuples and pass `email=` in `reset_database`. Add `backfill_seed_emails(db) -> int`. In `app/main.py` lifespan: `added = init_db()`; inside the existing `with SessionLocal() as db:` keep `seed_if_empty(db)` and then `if added: backfill_seed_emails(db)`. Do not touch `DEMO_PASSWORD` (C-3). Tests: TC-15, TC-16, and the backfill half of TC-06.
- **T-03** Create `app/services/profile.py` per § 3 (no FastAPI imports, like `portfolio.py`). Unit tests in F-15 for `normalize_email`: None, stripped valid, empty, whitespace-only, missing `@`, missing domain dot, space inside, 64/65-char local part, 254/255 total, non-string.
- **T-04** In `app/schemas.py` add `email: str | None = None` to `UserOut` (also flows into the existing `POST /api/auth/login` response; additive) and add `ProfileUpdateIn`. In `app/routers/auth.py` add `_require_me`, switch `api_me` to it, add `api_update_me` per ADR-4, mapping `ProfileValidationError` -> 400, `EmailConflictError` -> 409, `OperationalError` -> 503; declare `response_model=UserOut` and document 400/401/409/503 in `responses=`. Tests: TC-02, -03, -05, -07..-12, -22..-30 (503 via `app.dependency_overrides[get_db]` yielding a session whose `get`/`commit` raises `OperationalError`; always clear overrides in a fixture finaliser).
- **T-05** In `app/templates/base.html` inside `.who`, after the username: `{% if user.email %}<span id="nav-email" class="email">{{ user.email }}</span>{% endif %}`; add `<a href="/profile/edit" class="{{ 'active' if path.startswith('/profile') }}">Edit Profile</a>` before the spacer. Style `.topnav .email` in `app/static/style.css`. Tests: TC-04, TC-13, TC-14 on `/`, `/trades`, `/prices`.
- **T-06** Add the two page routes to `app/routers/pages.py` using `_base_ctx` and `require_page_user`; create F-09 and F-10 per ADR-5 with a6 labels: heading "Edit Profile", label "Email Address" for `<input type="email" id="email" name="email">`, helper text "Optional. Used for notifications.", button "Save Changes" (`hx-disabled-elt` shows "Saving…" via `htmx-request` class), link "Cancel" to `/`, success banner "Your profile has been updated.", error banner with the service message or "Something went wrong. Please try again.". Add `.banner` styles to F-12. Tests: TC-17..TC-21.
- **T-07** Add `mm:email` next to `mm:username` in the TTL with `rdfs:label "email"@en` and a `skos:definition`. Add the `email` term to `mapping.json` after `username`. Run `uv run --no-project pytest tests/test_ontology.py`.
- **T-08** Add a short "API" section listing `GET /api/auth/me` (now includes `email`) and `PATCH /api/auth/me` (body `{"email": "..."}` or `null`), the `/profile/edit` page, the seed emails, and that an existing `margin_monitor.db` gains the column on next start (delete the file to return to a clean seed).

Requirement mapping: FR-1 -> T-01..T-08. AC mapping: FR-1-AC-1 -> T-01; FR-1-AC-2 -> T-04; FR-1-AC-3 -> T-05; FR-1-AC-4 -> T-01, T-03, T-04; FR-1-AC-5 -> T-04; FR-1-AC-6 -> T-05; FR-1-AC-7 -> T-02; FR-1-AC-8 -> T-03, T-04, T-06. Story EPIC-1/AISDLCDEMO-1 ACs 1..8 map to the same tasks (identical text). NFRs: none in trace.

Complexity totals: S 4 (T-02, T-05, T-07, T-08) · M 4 (T-01, T-03, T-04, T-06) · L 0.

## 6. Carry-Forward Risks and Conditions

### Risks addressed by tasks
| Risk id | Severity | NFR / FR | Addressed by |
|---------|----------|----------|--------------|
| R-01    | HIGH     | FR-1 (a4, C-5) | Cross-user read or write of email: identity only from session, unknown fields rejected. T-04, T-06; TCs WP-01-TC-11, -18, -27, -28, -29 |
| R-02    | HIGH     | FR-1 (a2, SD-02) | Existing local `margin_monitor.db` breaks after the model change. T-01, T-02; TC WP-01-TC-06 |
| R-05    | MEDIUM   | FR-1 (a1) | Duplicate emails under concurrent updates: unique index + 409. T-01, T-03, T-04; TCs WP-01-TC-07, -08 |
| R-06    | MEDIUM   | FR-1 (C-11) | Ontology/mapping drift fails `tests/test_ontology.py`. T-07 |

### Risks accepted (carry-forward)
| Risk id | Severity | NFR / FR | Rationale |
|---------|----------|----------|-----------|
| R-03    | LOW      | FR-1 (a6) | Banner auto-dismiss after 5 s needs client-side script; the banner is otherwise as specified. Deferred to a UI follow-up (ADR-5). |
| R-04    | LOW      | FR-1 (a4 §9, C-10) | a4 asks for WARN/ERROR logs on 400/503 through an existing logging utility; none exists in this app. Not introduced here (C-10 gap stays open). |
| R-07    | LOW      | FR-1 (a2 §3.3) | No down migration; rollback is deleting the local SQLite file (synthetic data only, C-4). |
| R-08    | LOW      | FR-1 | No browser e2e runner; client-side HTMX behaviour is verified manually (WP-01-TC-31) during `/10jumps-validate-feature`. |

NFRs: none in `trace.nfr_ids`; nothing to route.

### Assumptions on open spec defects
| Defect | Assumption | Affected tasks |
|--------|------------|----------------|
| SD-01  | Follow a1: `String(255)` nullable with unique index `uq_users_email`; values over 254 rejected; duplicate -> 409 | T-01, T-03, T-04 |
| SD-02  | No migration tool; idempotent additive step in `init_db` plus seed backfill on the upgrading start; no down script | T-01, T-02 |
| SD-03  | a3 governs PATCH validation and 400/503 bodies; 401 keeps existing `{"detail": ...}`; 409 `EMAIL_CONFLICT` per a1; missing user row stays 401 | T-04 |
| SD-04  | Page at `/profile/edit` posting to page route `POST /profile/edit` that shares `profile.update_email`; empty form value clears | T-06 |
| SD-05  | FR-1-AC-1..3 verified as regressions; seed emails `<username>@example.org`; AC-8 = a5/a6 own-email edit page; story description text unused | T-01, T-02, T-04, T-05, T-06 |

## 7. Test Strategy

Runner: pytest (`uv run --no-project pytest`, coverage in CI with `--cov=app`); lint `uv run --no-project ruff check .`. HTTP-level checks use FastAPI `TestClient` with the existing `client` / `trader_a` / `trader_b` / `risk_mgr` fixtures in `tests/conftest.py` (in-memory SQLite, reseeded per test). No new runner or dependency.

| Layer       | Runner / execution            | TCs covered | Notes |
|-------------|-------------------------------|-------------|-------|
| Unit        | pytest                        | (unit tests per task) | `normalize_email` (T-03), `ensure_user_email_column` / `backfill_seed_emails` (T-01, T-02) in `tests/test_profile.py` |
| Integration | pytest + TestClient           | WP-01-TC-01, -02, -04, -05, -06, -07, -08, -10, -12, -13, -14, -15, -16, -17, -19, -20, -21, -22, -23, -24, -25, -26, -30 | schema, API, nav and page behaviour; TC-06 uses a temporary SQLite file |
| Contract    | pytest + TestClient           | WP-01-TC-09 | asserts the a3 `UserProfile` keys and types on `GET /api/auth/me` |
| Security    | pytest + TestClient           | WP-01-TC-03, -11, -18, -27, -28, -29 | session-only identity, anonymous rejection, no mass assignment, role rules (C-5) |
| E2E         | human (browser)               | WP-01-TC-31 | manual: client-side HTMX swap, disabled "Saving…" button, in-place nav update; no e2e runner in harness.yaml |
| Regression  | pytest                        | existing `tests/test_auth.py`, `tests/test_api.py`, `tests/test_calculations.py`, `tests/test_ontology.py` | must pass unchanged |

Task-to-TC production: T-01 -> TC-01, -06; T-02 -> TC-06, -15, -16; T-04 -> TC-02, -03, -05, -07..-12, -22..-30; T-05 -> TC-04, -13, -14; T-06 -> TC-17..-21; TC-31 manual.

Coverage audit (`test-cases.json`): FR-1-AC-1..8 and EPIC-1/AISDLCDEMO-1-AC-1..8 all covered; NFRs none; `uncovered: []`.

## Plan validation

- Date: 2026-12-08T07:25:00Z
- Verdict: PASS
- Contract binding:          PASS-with-warnings (round 1; 0 blocking). a1 PASS (unique index, 409). a2 WARNING: uniqueness and missing down script diverge from a2, covered by SD-01/SD-02 and R-07. a3 WARNING: page route `POST /profile/edit` and 409 not declared in a3, covered by SD-03/SD-04; `GET`/`PATCH /api/auth/me` match a3. a4 WARNING: unknown fields rejected (a3) instead of ignored, missing user stays 401, no telemetry, covered by SD-03 and R-04. a5 WARNING: server-rendered page instead of SPA store, covered by SD-04. a6 not_checked (ui_wireframe; human review at Plan Approval). a7 WARNING: 422/500 and `/edit-profile` superseded by a3/a5, covered by SD-03/SD-04.
- Wiring:                    PASS  (F-06 consumed by F-07, F-08; F-09/F-10 rendered by F-08; F-02 result consumed by F-03; F-05 backfill consumed by F-03; routers already registered in app/main.py; F-15 leaf)
- Docs:                      PASS  (T2 fires: PATCH /api/auth/me, GET/POST /profile/edit -> T-08 README API section; T1, T3, T4 do not fire)
- Runner-setup:              PASS  (automatable contract TC WP-01-TC-09 runs on pytest, already installed and configured; e2e WP-01-TC-31 is manual)
- Cross-section:             PASS  (integration, contract, security TCs produced by T-01..T-06; all 16 files covered by tasks; no task references a file outside the table; all 31 TCs in § 7)
- Config drift:              PASS  (no new dependency, service, port or env var; ADR-3 avoids email-validator)
- Requirements coverage:     PASS  (FR-1 in T-01..T-08)
- NFR routing:               PASS  (trace.nfr_ids is empty)
- Approved artifact refs:    PASS  (a1, a2, a3, a4, a5, a6, a7 in header Trace, § 1 Upstream design decisions and task Trace cells)
- Rounds:                    1
