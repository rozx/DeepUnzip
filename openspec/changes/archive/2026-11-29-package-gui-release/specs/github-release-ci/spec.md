## MODIFIED Requirements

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

### Requirement: Consistent version and complete downloadable assets
The release SHALL use `vX.Y.Z` from the consistent project version declarations, include five console archives, five graphical archives and a checksum index that lists all ten, preserve Unix execute permissions, and include redistribution notices. Missing assets, inconsistent versions, or checksum mismatches SHALL block publication. Console archives SHALL be named `deepunzip-vX.Y.Z-<target>.<ext>` and graphical archives `deepunzip-gui-vX.Y.Z-<target>.<ext>`, where:

- `<target>` is one of `windows-x64`, `macos-x64`, `macos-arm64`, `linux-x64`, `linux-arm64`;
- `<ext>` is `.zip` for Windows and `.tar.gz` otherwise.

Each console archive SHALL contain the `deepunzip` executable. Each graphical archive SHALL contain the folder `deepunzip-gui` with the `deepunzip-gui` executable on Windows and Linux, and `DeepUnzip.app` on macOS.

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
- **THEN** the Windows graphical asset SHALL be `deepunzip-gui-vX.Y.Z-windows-x64.zip` containing `deepunzip-gui/deepunzip-gui.exe`
- **AND** the macOS ARM64 graphical asset SHALL be `deepunzip-gui-vX.Y.Z-macos-arm64.tar.gz` containing `DeepUnzip.app`
