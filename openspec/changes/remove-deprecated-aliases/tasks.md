## 1. Tests first

- [ ] 1.1 `tests/test_identity.py`: the Poetry scripts no longer contain `main` or `cuz`; `deepunzip.main` has no `main_alias` or `cuz_alias`; `deepunzip` and `dz` are unchanged. Remove the two alias tests.
- [ ] 1.2 The message catalog has no `cli.deprecated_alias` key.

## 2. Implementation

- [ ] 2.1 `pyproject.toml`: remove the two script entries and their comment.
- [ ] 2.2 `deepunzip/main.py`: remove `_deprecated_alias`, `main_alias` and `cuz_alias`.
- [ ] 2.3 `deepunzip/modules/i18n.py`: remove `cli.deprecated_alias`.

## 3. Documentation

- [ ] 3.1 Remove mentions of `poetry run main` and `poetry run cuz` from the five READMEs, `AGENTS.md`, `CLAUDE.md` and `openspec/project.md`.
- [ ] 3.2 Release notes for 3.0.0: the removal under breaking changes, with the replacement.

## 4. Validation

- [ ] 4.1 `poetry install`, then `poetry run deepunzip --help` and `poetry run dz --help` work and `poetry run cuz` does not exist.
- [ ] 4.2 `poetry run pytest -q`, `flake8`, `mypy`, `black`.
- [ ] 4.3 `openspec validate remove-deprecated-aliases --strict`.
