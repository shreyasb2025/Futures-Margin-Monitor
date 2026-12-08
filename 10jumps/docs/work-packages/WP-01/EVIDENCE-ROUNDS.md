# WP-01 evidence rounds

| Round | typecheck | unit_tests | lint | runtime | compile | design_check | Action |
|-------|-----------|------------|------|---------|---------|--------------|--------|
| 1 | N/A (AF-09) | FAIL exit 4 (`No module named 'app'` at conftest import) | FAIL exit 1 (6 errors, all in `10jumps/scripts/validate_upstream.py`) | PASS (/health 200, boot log clean) | N/A (AF-10) | N/A (AF-11) | Both FAILs predate WP-01 and need edits outside the file plan (pyproject.toml / project-commands.yaml / harness script). No in-scope code fix exists, so escalated after round 1 instead of rounds 2-3. |
| 2 | N/A (AF-09) | PASS exit 0 (`164 passed, 1 warning in 19.80s`) | PASS exit 0 (`All checks passed!`) | PASS (/health 200, / 303 -> /login 200, boot log clean) | N/A (AF-10) | N/A (AF-11) | Re-run after human config fix in pyproject.toml (`pythonpath = ["."]`, `extend-exclude = ["10jumps"]`). No code or check changed by the agent. READY. |
| 3 | N/A (AF-09) | PASS exit 0 (`164 passed, 1 warning in 19.67s`) | PASS exit 0 (`All checks passed!`) | PASS (/health 200, / 303 -> /login 200, boot log clean; trader_a nav `<span id="nav-email" class="email">trader_a@example.org</span>`) | N/A (AF-10) | N/A (AF-11) | Re-run after flag-resolution edits (base.html, style.css, test_profile.py, PLAN.md, spec-defects). No code or check changed by the agent. READY. |
