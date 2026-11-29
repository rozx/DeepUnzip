## Context

`pyproject.toml` defines four command-line scripts for the tool: `deepunzip`, `dz`, and the deprecated `main` and `cuz`, which call `main.main_alias` and `main.cuz_alias`. Both print the catalog message `cli.deprecated_alias` ("will be removed in 3.0.0") to stderr unless `--json` is set, then run the normal command. `tests/test_identity.py` pins the two script entries and the notice. The canonical requirement "Deprecated developer aliases" says they remain available throughout 2.x.

## Goals / Non-Goals

**Goals:**
- Keep the promise printed since 2.0.0.

**Non-Goals:**
- Changing `deepunzip`, `dz`, or the project's own Poetry scripts (`build`, `bump`, ...).
- Keeping a stub that prints "removed". A command that no longer exists fails clearly enough in the shell.

## Decisions

### D1. Remove, do not stub
The two script entries, their functions and the message are deleted. After `poetry install` the commands no longer exist.

## Risks / Trade-offs

- [A developer's script still calls `poetry run cuz`] → it fails with "command not found"; the release notes name the replacement.

## Migration Plan

Release notes for 3.0.0 list the removal under breaking changes with the replacement `deepunzip` (or `dz`).

## Open Questions

- None.
