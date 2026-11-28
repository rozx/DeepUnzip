## Why

Since the rename to DeepUnzip in 2.0.0, the developer commands `main` and `cuz` have printed "deprecated and will be removed in 3.0.0". The next release is 3.0.0, so the promise is due.

## What Changes

- **BREAKING**: the Poetry scripts `main` and `cuz` are removed. `deepunzip` and its short alias `dz` are the only commands.
- The deprecation notice and its message-catalog entry are removed with them.
- Release packages are not affected: they contain the `deepunzip` executable only. The removal concerns people who run the tool from a source checkout or a Python install.

Dependency order: none. It ships in release 3.0.0.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `project-identity`: the requirement "Deprecated developer aliases" is removed.

## Impact

- Code: `pyproject.toml` (two script entries and their comment), `deepunzip/main.py` (`_deprecated_alias`, `main_alias`, `cuz_alias`), `deepunzip/modules/i18n.py` (key `cli.deprecated_alias`, five languages).
- Tests: `tests/test_identity.py` (the alias assertions and the two alias tests become a test that the scripts are gone).
- Documentation: any mention of `poetry run main` or `poetry run cuz` in the five READMEs, `AGENTS.md`, `CLAUDE.md` and `openspec/project.md`; the release notes for 3.0.0.
