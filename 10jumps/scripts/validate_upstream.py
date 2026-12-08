#!/usr/bin/env python3
"""
validate_upstream.py — Validate an upstream artifact JSON file against its schema.

Usage:
    python3 10jumps/scripts/validate_upstream.py <artifact_path> <schema_name>

Arguments:
    artifact_path   Path to the JSON file to validate (relative or absolute).
    schema_name     One of: prd, design_handoff

Schemas are read from 10jumps/docs/contracts/upstream/<schema_name>.schema.json
relative to the repo root (the directory that contains 10jumps/harness.yaml).

Exit codes:
    0 — valid
    1 — validation error(s) — errors printed to stderr
    2 — usage or I/O error
"""

import json
import pathlib
import sys

try:
    import jsonschema
    from jsonschema import validate, ValidationError, SchemaError
except ImportError:
    print("ERROR: jsonschema not installed. Run: pip install jsonschema", file=sys.stderr)
    sys.exit(2)

SUPPORTED = {"prd", "design_handoff"}


def find_workspace_root(start: pathlib.Path) -> pathlib.Path:
    """Walk up to the repo root, the directory that contains 10jumps/harness.yaml."""
    candidate = start.resolve()
    for parent in [candidate, *candidate.parents]:
        if (parent / "10jumps" / "harness.yaml").is_file():
            return parent
    return start.resolve()


def main() -> int:
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <artifact_path> <schema_name>", file=sys.stderr)
        print(f"  schema_name must be one of: {', '.join(sorted(SUPPORTED))}", file=sys.stderr)
        return 2

    artifact_path = pathlib.Path(sys.argv[1])
    schema_name = sys.argv[2]

    if schema_name not in SUPPORTED:
        print(f"ERROR: Unknown schema '{schema_name}'. Supported: {', '.join(sorted(SUPPORTED))}", file=sys.stderr)
        return 2

    if not artifact_path.exists():
        print(f"ERROR: File not found: {artifact_path}", file=sys.stderr)
        return 2

    workspace_root = find_workspace_root(pathlib.Path(__file__).parent)
    schema_path = workspace_root / "10jumps" / "docs" / "contracts" / "upstream" / f"{schema_name}.schema.json"

    if not schema_path.exists():
        print(f"ERROR: Schema not found: {schema_path}", file=sys.stderr)
        return 2

    try:
        with artifact_path.open() as f:
            instance = json.load(f)
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in {artifact_path}: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"ERROR: Cannot read {artifact_path}: {e}", file=sys.stderr)
        return 2

    try:
        with schema_path.open() as f:
            schema = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        print(f"ERROR: Cannot load schema {schema_path}: {e}", file=sys.stderr)
        return 2

    validator = jsonschema.Draft7Validator(schema)
    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.path))

    if errors:
        print(f"INVALID: {artifact_path} ({len(errors)} error(s))", file=sys.stderr)
        for err in errors:
            path = " > ".join(str(p) for p in err.absolute_path) or "<root>"
            print(f"  [{path}] {err.message}", file=sys.stderr)
        return 1

    print(f"VALID: {artifact_path} conforms to schema '{schema_name}'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
