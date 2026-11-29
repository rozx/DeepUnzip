## ADDED Requirements

### Requirement: OpenSpec changes archived before the notes
Before writing the release notes, the skill SHALL sync every implemented OpenSpec change of the release into `openspec/specs/` and archive it, in dependency order, and SHALL point references in code and documentation to the archived paths. A change that is not implemented SHALL stay open and SHALL be named in the notes. An archive refused because a modified requirement drops an existing scenario SHALL be fixed by keeping the scenario under its name, never by skipping validation.

#### Scenario: Implemented change still open
- **WHEN** a change of the release is implemented but not archived
- **THEN** the skill SHALL archive it before it writes the notes
- **AND** `openspec validate --specs --strict` SHALL pass afterwards

## MODIFIED Requirements

### Requirement: Documentation and checks before the PR
Before opening the PR, the skill SHALL:

- bring every README language file, `AGENTS.md`, `CLAUDE.md` and `docs/*.md` in line with the release (`openspec/specs/`, the OpenSpec archive and older release notes excluded);
- after the version bump, regenerate the README screenshots (the terminal and the window) with `scripts/generate_screenshots.py`, and check that they show no real path, user name or password;
- run, on the project's Python, the test suite without and with the `gui` group, the type check, the graphical program's self-check from source, the source smoke test, release version, notes, engine and branch verification, the CLI `--help`, and `openspec validate --specs --strict`;
- commit the notes as `docs: add release notes for vX.Y.Z` and the doc updates as `docs: update docs for vX.Y.Z`, with commit messages that follow the maintainer's own rules.

A failing check SHALL stop the skill, and it SHALL NOT open the PR.

#### Scenario: Failing test
- **WHEN** `pytest` reports a failure during release preparation
- **THEN** the skill SHALL stop without pushing or opening the PR

#### Scenario: Graphical tests skipped
- **WHEN** the suite passes only because PySide6 is not installed
- **THEN** the skill SHALL also run it with the `gui` group before it continues

### Requirement: Labeled release PR
The skill SHALL ensure the repository has a `release` label, creating it if missing. It SHALL push the release branch, wait for the CI run of that push, and open the PR only when that run passed. When the release changed packaging, workflows or the Python version, or the last full build failed, it SHALL ask the maintainer whether to run the full five-target build before the PR. It SHALL open the PR with:

- base `main`;
- title `release: vX.Y.Z`;
- the `release` label;
- a body containing the release notes plus the session's attribution, written from a temporary file that is not committed.

The skill SHALL report the PR link and state that merging triggers the release workflow.

#### Scenario: Label missing
- **WHEN** the repository has no `release` label
- **THEN** the skill SHALL create it before opening the PR

#### Scenario: CI of the push failed
- **WHEN** the CI run of the pushed release branch fails
- **THEN** the skill SHALL fix it and push again instead of opening the PR
