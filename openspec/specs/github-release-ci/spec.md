# github-release-ci Specification

## Purpose
Automatically validate native builds and publish complete, versioned downloads when maintainers merge an explicitly labeled release pull request.

## Requirements

### Requirement: Five native build targets
CI SHALL run fast checks on every push and pull request to `main` or `release/**`, on Ubuntu and Windows. The fast checks are version and engine verification, compilation, the publisher syntax check, and the full unit test suite.

The release workflow SHALL test and build Windows x64, macOS x64/ARM64 and Linux x64/ARM64 on native hosted runners. A maintainer SHALL be able to request the same full build manually. Each full build SHALL verify the bundled engines, the existing test suite, and real source/standalone archive extraction before uploading an artifact. Each full build SHALL also build the graphical program for its target and run the packaged program's self-check before uploading the graphical artifact.

#### Scenario: Ordinary push
- **WHEN** a commit is pushed to `release/v2.0.0`
- **THEN** CI SHALL run the fast checks on Ubuntu and Windows
- **AND** it SHALL NOT build or package the five standalone targets

#### Scenario: A platform fails
- **WHEN** any platform's tests, build, or smoke check fails during a release build
- **THEN** the run SHALL fail and SHALL NOT publish a release

#### Scenario: A newer commit supersedes ordinary CI
- **WHEN** another push or PR update starts checks for the same event and ref
- **THEN** the older ordinary CI run SHALL be cancelled
- **AND** reusable release builds SHALL remain isolated from ordinary CI cancellation and publish only artifacts from their own workflow run

#### Scenario: Graphical self-check fails
- **WHEN** the packaged graphical program's self-check fails on any target during a release build
- **THEN** the run SHALL fail and SHALL NOT publish a release

### Requirement: Release trigger is an eligible merged PR
Publication SHALL occur only after a pull request whose source branch is `release/*` *in this repository* merges into `main` with the `release` label present at merge time. The workflow SHALL be triggered by the `pull_request` closed event, not `pull_request_target`. When the branch suffix after `release/`, with an optional leading `v` removed, has the form `X.Y.Z`, it SHALL equal the project version. Every release build and tag SHALL correspond to that PR's merge commit. Release runs SHALL be serialized in a single concurrency group and never cancelled.

#### Scenario: Eligible merge
- **WHEN** a labeled `release/v2.0.0` PR from this repository merges into `main` with project version `2.0.0`
- **THEN** the release pipeline SHALL build all five targets from that merge commit

#### Scenario: Branch version differs from the project version
- **WHEN** a labeled `release/v2.0.1` PR merges while the project version is `2.0.0`
- **THEN** the release workflow SHALL fail before any platform build

#### Scenario: Non-version branch suffix
- **WHEN** a labeled `release/rename` PR merges
- **THEN** the branch suffix SHALL NOT be compared with the project version

#### Scenario: Non-release event
- **WHEN** a PR is closed without merging, lacks the label, uses another source branch, comes from a fork, or targets another base branch
- **THEN** no release SHALL be published

### Requirement: Consistent version and complete downloadable assets
The release SHALL use `vX.Y.Z` from the consistent project version declarations, include five console archives, five graphical archives and a checksum index that lists all ten, preserve Unix execute permissions, and include redistribution notices. Missing assets, inconsistent versions, or checksum mismatches SHALL block publication. Console archives SHALL be named `deepunzip-vX.Y.Z-<target>.<ext>` and graphical archives `deepunzip-gui-vX.Y.Z-<target>.<ext>`, where:

- `<target>` is one of `windows-x64`, `macos-x64`, `macos-arm64`, `linux-x64`, `linux-arm64`;
- `<ext>` is `.zip` for Windows and `.tar.gz` otherwise.

Each console archive SHALL contain the `deepunzip` executable.

Each graphical archive SHALL contain the one-file `deepunzip-gui` executable at its top level on Windows and Linux, and `DeepUnzip.app` on macOS.

#### Scenario: All builds succeed
- **WHEN** all five verified console archives and all five verified graphical archives are available for one version
- **THEN** the release SHALL publish them together with release notes and `SHA256SUMS`

#### Scenario: Asset names for 2.0.0
- **WHEN** version 2.0.0 is released
- **THEN** the Windows asset SHALL be `deepunzip-v2.0.0-windows-x64.zip` containing `deepunzip.exe`
- **AND** the Linux ARM64 asset SHALL be `deepunzip-v2.0.0-linux-arm64.tar.gz` containing `deepunzip`

#### Scenario: A graphical archive is missing
- **WHEN** nine of the ten archives are available for one version
- **THEN** the release SHALL NOT be published

#### Scenario: Graphical asset names
- **WHEN** a version `X.Y.Z` with the graphical program is released
- **THEN** the Windows graphical asset SHALL be `deepunzip-gui-vX.Y.Z-windows-x64.zip` containing `deepunzip-gui.exe`
- **AND** the macOS ARM64 graphical asset SHALL be `deepunzip-gui-vX.Y.Z-macos-arm64.tar.gz` containing `DeepUnzip.app`

### Requirement: Safe publication retries
An interrupted draft for the same version and merge commit SHALL be resumable. Published releases SHALL remain unchanged, and existing tags SHALL never move to another commit.

#### Scenario: Conflicting version
- **WHEN** a version's existing tag or draft belongs to a different commit
- **THEN** publication SHALL fail without replacing that tag or release

#### Scenario: Retry after upload failure
- **WHEN** publication is rerun for its own unpublished draft and identical merge commit
- **THEN** the complete asset set SHALL be uploaded and verified before the draft becomes public

### Requirement: Version-specific repository release notes
The release body SHALL use the exact Markdown contents of `docs/releaseNotes/vX.Y.Z.md` from the same merge commit being built. Missing or empty notes SHALL fail before platform builds begin. GitHub-generated notes and files for other versions SHALL NOT be used as fallbacks.

#### Scenario: Matching release notes exist
- **WHEN** the project version is `2.0.0` and `docs/releaseNotes/v2.0.0.md` is nonempty
- **THEN** a new release or resumed draft SHALL publish that file's contents as its body

#### Scenario: Release notes are missing or empty
- **WHEN** the exact version's release notes file is missing or contains only whitespace
- **THEN** the release workflow SHALL fail during prepare without building or creating a release

### Requirement: Graphical packages carry the desktop's window plug-in
Every graphical package SHALL carry the window plug-in of its system's desktop: in the app bundle on macOS, inside the one-file executable on Windows and Linux. The release build SHALL check this before uploading, because the self-check runs without a display and passes without the plug-in.

#### Scenario: Window plug-in missing
- **WHEN** the graphical program of a target does not carry its desktop's window plug-in
- **THEN** the release build SHALL fail
