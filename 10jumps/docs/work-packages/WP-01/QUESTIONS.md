# WP-01 questions

- May WP-01 fix the configured test command, which fails on unmodified main (`No module named 'app'`)? Options: add `pythonpath = ["."]` to `[tool.pytest.ini_options]` in pyproject.toml (outside the file plan), or change `test:`/`test_unit:` in project-commands.yaml (and CI) to `uv run --no-project python -m pytest` · task: — (evidence unit_tests) · refs: AF-04
- How should `uv run --no-project ruff check .` treat the harness directory `10jumps/` (6 errors in untracked `10jumps/scripts/validate_upstream.py`)? Options: add `extend-exclude = ["10jumps"]` to `[tool.ruff]`, fix the harness script, or scope `lint:` to `app tests` · task: — (evidence lint) · refs: AF-05
