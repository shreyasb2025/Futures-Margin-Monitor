# Code Review — WP-01 (working tree vs main)

- Date: 2026-12-08
- Mode: wp (uncommitted working tree against base `main`)
- Files reviewed: 16 (12 modified, 4 new WP files; plus 1 out-of-plan file noted below)
- Verdict: PASS

## Executive summary
WP-01 adds an optional, unique, nullable `users.email`, an in-place upgrade step, seed emails, `GET`/`PATCH /api/auth/me`, a server-rendered edit-profile page, nav changes, and the ontology term. The diff matches PLAN § 1 (ADR-1..ADR-6, D-07), the § 2 file plan and the a1/a3/a5 contracts. Constraints C-3, C-4, C-5, C-11 hold. Identity comes only from the session, no email is logged (no logging calls in any changed file), and rendering is autoescaped. `pytest` (164 passed) and `ruff check` are clean. One medium scope finding (stray `uv.lock`) and one low design nit.

## Findings summary

| Severity | Count | Category distribution |
|----------|-------|-----------------------|
| CRITICAL | 0 | — |
| HIGH     | 0 | — |
| MEDIUM   | 1 | scope-creep (1) |
| LOW      | 1 | design-conformance (1) |

Design-conformance: 1 · ADR violations: 0 · Scope-creep: 1

## Detailed findings

### MEDIUM
**M-1 — Unplanned `uv.lock` added**
- Category: scope-creep
- Code reference: `uv.lock:1` (new file, 8 lines; staged)
- Source: PLAN.md § 2 file plan (F-01..F-16, no lockfile; "no new dependency"); rule 10jumps-surgical-changes
- Description: `uv.lock` is a byproduct of running `uv run --no-project` and describes a virtual package with no dependencies. It traces to no task and is not in the file plan.
- Suggested fix: Unstage and delete it (or add to `.gitignore` as a separate decision) before commit; do not include in the WP commit.

### LOW
**L-1 — `#nav-email` span is always rendered**
- Category: design-conformance
- Code reference: `app/templates/base.html:19`
- Source: a5 / PLAN T-05 ("renders email only when non-empty": `{% if user.email %}`)
- Description: The span is rendered unconditionally and hidden with `.topnav .email:empty` in `style.css`. This is a sensible way to keep the OOB swap target on the page when the email is cleared, so behaviour matches a5 visually, but the markup differs from the plan text.
- Suggested fix: Accept as-is and note the reason in the PR body, or render the span conditionally and let the OOB swap handle insertion.

## What went well
- ADR-1: `ensure_user_email_column` is idempotent, runs the duplicate check in one transaction after the ALTER (as per the AF-01 correction), and backfill runs only on the upgrading start (`app/main.py:20-24`).
- ADR-2/3/4: unique index in the model, `IntegrityError` mapped to `EmailConflictError` with rollback, stdlib validation with 254/64 limits, exact a3 400/409/503 bodies, 401 unchanged, no global handler.
- C-5: no client-supplied id; PATCH rejects unknown fields; page routes use `require_page_user`.
- C-3/C-4/C-11: `DEMO_PASSWORD` untouched, `example.org` seeds, `mm:email` and mapping entry added; ontology tests pass.
- Security and privacy: no logging or `print` in changed app files; email is autoescaped in templates; pages are ARIA-labelled (`role=status`/`alert`, `aria-invalid`, `aria-describedby`, label for each input).
- Performance: sync DB work offloaded via `run_in_threadpool`; no N+1 or list endpoints introduced.
- Tests: 42 tests in `tests/test_profile.py`; full suite 164 passed, ruff clean.

## Recommendation
PASS — remove `uv.lock` from the commit (M-1), optionally note L-1 in the PR body Carry-forward, then continue to commit and `/10jumps-security-review WP-01`.
