@10jumps/README.md
@10jumps/docs/config/project-commands.yaml

# Futures Margin Monitor - project memory

Demo web app showing a futures trader's positions, trades, P&L and margin. Synthetic data only; not affiliated with any exchange. Harness workflow and checkpoints: see `10jumps/README.md`.

## Workflow

Once: `/10jumps-init` then `/10jumps-scaffold`. Per build: `/10jumps-ingest` then `/10jumps-plan-program`. Per work package: `/10jumps-plan-implementation`, `/10jumps-implement`, `/10jumps-security-review`, human merge.

## Human checkpoints

- Plan Approval before any code for a work package.
- Flag triage (`/10jumps-human-review`) before commit.
- A human merges each `wp/<WP-ID>` branch.

## Conventions

- Never push directly to `main`; work on `wp/<WP-ID>` branches.
- `uv run --no-project ruff check .` must pass before commit.
- `uv run --no-project pytest` must pass before commit (CI adds `--cov=app`).
- Non-risk-manager reads are scoped to the user's own account (`app/services/auth.py`).
- `SESSION_SECRET` comes from the environment; never hardcode secrets.

## Personas

- Trader (`trader_a`, `trader_b`; role `mm:TraderRole`): monitor own positions, trades, P&L and margin; sees own account only.
- Risk manager (`risk_mgr`; role `mm:RiskManagerRole`): monitor margin across all accounts.

## Domain glossary

Source of truth is the ontology in `ontology/` (OWL/Turtle + `mapping.json`, checked by `tests/test_ontology.py`). Add or change terms there, not here.

## Target platforms

Local developer machine, modern desktop browser; Python 3.11+ via uv. No cloud deployment.

## Branch conventions

`wp/<WP-ID>`; never commit directly to `main`.

## Commit format

Conventional Commits: `type(scope): summary`.

## PR conventions

Title `type(scope): summary`; body sections: Summary, Test plan, Migration, Carry-forward.

## Where to look

| What | Where |
|---|---|
| Build / test / dev commands | `10jumps/docs/config/project-commands.yaml`, `10jumps/docs/config/stack-smoke.md` |
| Stack idioms, anti-patterns | `.claude/skills/<framework>-patterns/SKILL.md` (none for fastapi) |
| Cross-cutting rules | `.claude/rules/*-baseline.md` |
| Architectural decisions | `10jumps/docs/adr/` |
| Per-work-package artefacts | `10jumps/docs/work-packages/<WP>/` |
| Upstream inputs | `10jumps/inputs/`, `10jumps/docs/build/bundle.json` |
| Build config | `10jumps/harness.yaml`, `10jumps/docs/config/` |
| Domain terms | `ontology/` |
