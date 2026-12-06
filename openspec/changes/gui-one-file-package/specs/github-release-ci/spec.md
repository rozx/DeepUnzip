## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Graphical packages carry the desktop's window plug-in
Every graphical package SHALL carry the window plug-in of its system's desktop: in the app bundle on macOS, inside the one-file executable on Windows and Linux. The release build SHALL check this before uploading, because the self-check runs without a display and passes without the plug-in.

#### Scenario: Window plug-in missing
- **WHEN** the graphical program of a target does not carry its desktop's window plug-in
- **THEN** the release build SHALL fail
