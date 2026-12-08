# Validation report - WP-01

- Date: 2026-12-08T17:45:00Z
- Verdict: PASS (automatable TCs); TC-31 manual, needs human follow-up
- Mode: full (generate)
- Total: 31   Passed: 30   Failed: 0   Errored: 0   Flaky: 0   Skipped manual: 1
- Duration: ~600 seconds

Verdict justification: all 30 automatable TCs PASS on first attempt, stack smoke PASS, all 8 PLAN tasks PASS. Manual TC-31 is non-blocking and has no recorded result.

### Summary

| Layer        | Total | Pass | Fail | Error | Flaky |
|--------------|-------|------|------|-------|-------|
| Stack smoke  |   1   |   1  |   0  |   0   |   0   |
| Unit         |   0   |   0  |   0  |   0   |   0   |
| Integration  |  23   |  23  |   0  |   0   |   0   |
| Contract     |   1   |   1  |   0  |   0   |   0   |
| Security     |   6   |   6  |   0  |   0   |   0   |
| E2E (manual) |   1   |   -  |   -  |   -   |   -   |

Counts by TC type: integration 23, contract 1 (TC-09), security 6 (TC-03, 11, 18, 27, 28, 29), e2e manual 1 (TC-31).

Stack smoke: web (`uvicorn app.main:app --host 127.0.0.1 --port 8000`): PASS. `/` returned 303, `/health` 200, `/login` 200, unauthenticated `/api/auth/me` 401. Server stopped; margin_monitor.db created by the run deleted.
Whole-suite cross-check: `uv run --no-project pytest` -> 164 passed; `ruff check .` -> All checks passed.

## Task completion verification

| Task | Target file | Existence | Section match | Verdict |
|------|-------------|-----------|---------------|---------|
| T-01 | app/models.py, app/database.py, tests/test_profile.py | yes | n/a (feature; non-empty, changed vs base) | PASS |
| T-02 | app/seed.py, app/main.py, tests/test_profile.py | yes | n/a | PASS |
| T-03 | app/services/profile.py, tests/test_profile.py | yes | n/a | PASS |
| T-04 | app/schemas.py, app/routers/auth.py, tests/test_profile.py | yes | n/a | PASS |
| T-05 | app/templates/base.html, app/static/style.css (`.topnav .email`) | yes | yes (grep `.topnav .email`) | PASS |
| T-06 | app/routers/pages.py, app/templates/profile.html, app/templates/_profile_form.html | yes | n/a | PASS |
| T-07 | ontology/margin-monitor.ttl (`mm:email`), ontology/mapping.json (`email`) | yes | yes (both identifiers found) | PASS |
| T-08 | README.md (profile API, `## Edit profile`, seed emails, DB upgrade) | yes | yes (all four topics found) | PASS |

state.json impl_tasks T-01..T-08: all status `done`.

### Passed

| TC id | Test (tests/test_profile.py) |
|---|---|
| WP-01-TC-01 | test_users_table_gains_nullable_email_and_keeps_existing_columns |
| WP-01-TC-02 | test_me_keeps_existing_fields |
| WP-01-TC-03 | test_me_without_session_is_401_without_user_data |
| WP-01-TC-04 | test_nav_still_shows_username_and_role |
| WP-01-TC-05 | test_user_without_email_signs_in_and_sees_pages |
| WP-01-TC-06 | test_ensure_user_email_column_upgrades_old_database_and_is_idempotent |
| WP-01-TC-07 | test_several_users_may_have_null_email |
| WP-01-TC-08 | test_duplicate_email_is_409 |
| WP-01-TC-09 | test_me_matches_user_profile_contract |
| WP-01-TC-10 | test_me_returns_seeded_email |
| WP-01-TC-11 | test_me_identity_comes_from_session_only |
| WP-01-TC-12 | test_get_me_returns_503_when_database_unreachable |
| WP-01-TC-13 | test_nav_shows_email_after_username |
| WP-01-TC-14 | test_nav_omits_email_when_not_set |
| WP-01-TC-15 | test_seed_users_have_distinct_example_org_emails |
| WP-01-TC-16 | test_admin_reset_restores_seed_emails |
| WP-01-TC-17 | test_edit_profile_page_shows_current_email_and_read_only_identity |
| WP-01-TC-18 | test_edit_profile_requires_session |
| WP-01-TC-19 | test_edit_profile_saves_valid_email_and_refreshes_nav |
| WP-01-TC-20 | test_edit_profile_invalid_email_shows_error_and_changes_nothing |
| WP-01-TC-21 | test_edit_profile_empty_email_clears_it |
| WP-01-TC-22 | test_patch_me_valid_email_is_trimmed_and_returned |
| WP-01-TC-23 | test_patch_me_null_clears_email |
| WP-01-TC-24 | test_patch_me_rejects_malformed_email |
| WP-01-TC-25 | test_patch_me_length_boundary |
| WP-01-TC-26 | test_patch_me_rejects_empty_or_non_object_body |
| WP-01-TC-27 | test_patch_me_rejects_unknown_fields |
| WP-01-TC-28 | test_patch_me_without_session_is_401 |
| WP-01-TC-29 | test_each_role_edits_only_own_email_and_role_rules_hold |
| WP-01-TC-30 | test_patch_me_returns_503_when_database_unreachable |

Flow mapping: existing tests in tests/test_profile.py implement the TCs (docstring ids); no separate flow files were generated (instruction: do not modify tests). `flow_path` records `tests/test_profile.py::<test>`. Evidence: 10jumps/docs/work-packages/WP-01/evidence/validation-pytest-profile.txt (75 passed for the file).

### Flaky tests
None.

### Performance budget breaches
None (no performance TCs; no NFRs in scope).

### Regression coverage
No regression-tagged TCs.

### Failed (bug blocks)
None.

### Errored
None.

### Manual follow-up

- WP-01-TC-31 - Edit-profile form behaves as the wireframe in a real browser. No recorded result; NOT claimed as passed. Added to state.json `pending_carry_forward` (carry-forward gate). Related accepted risk R-03 (banner auto-dismiss not implemented) is already recorded.

### Budget-unparseable NFRs
None.

### Proof of run

- session_id:        not exposed to the agent
- bash_invocations:  11
- test_runner_runs:  32 (1 file run, 30 per-TC runs, 1 full suite)
- stack_smoke_runs:  1
- duration_seconds:  ~600
- timestamp:         2026-12-08T17:45:00Z
