> **SUPERSEDED 2026-12-08T17:24:00Z** by evidence round 2 (see EVIDENCE-ROUNDS.md and state.json `impl_evidence`). Both FAILs below were resolved by the pyproject.toml config change; all applicable dimensions now PASS. Kept for audit history only.

# WP-01 evidence escalation

Status: BLOCKED after round 1. Escalated early because neither failure can be fixed inside the WP-01 file plan.
The WP-01 code itself passes; the configured commands fail for reasons that predate this work package.

## Persistent FAILs

| Dimension | Command | Exit | Root cause | Log |
|---|---|---|---|---|
| unit_tests | `uv run --no-project pytest` | 4 | The `pytest` console script does not add the project root to `sys.path`; `tests/` has no `__init__.py` and `[tool.pytest.ini_options]` has no `pythonpath`, so `tests/conftest.py` cannot import `app`. Reproduced with WP-01 tracked changes stashed (`evidence/diag-unit-tests-on-main.log`). CI runs the same command. | `evidence/unit-tests.log` |
| lint | `uv run --no-project ruff check .` | 1 | `ruff check .` includes the untracked harness directory `10jumps/`; all 6 errors are in `10jumps/scripts/validate_upstream.py` (I001, 3x F401, 2x E501). | `evidence/lint.log` |

## Diagnostics (not PASS evidence)

- `uv run --no-project python -m pytest`: exit 0, `164 passed, 1 warning` (`evidence/diag-unit-tests-python-m-pytest.log`).
- `uv run --no-project ruff check app tests`: exit 0, `All checks passed!` (`evidence/diag-lint-app-tests.log`).

## Decision needed (see QUESTIONS.md, AF-04, AF-05)

1. Tests: add `pythonpath = ["."]` to `[tool.pytest.ini_options]` in `pyproject.toml`, or change `test:` / `test_unit:` (and CI) to `uv run --no-project python -m pytest`.
2. Lint: add `extend-exclude = ["10jumps"]` to `[tool.ruff]`, fix the harness script, or scope `lint:` to `app tests`.

After either change is approved, re-run the full evidence packet. No check was weakened or suppressed.
