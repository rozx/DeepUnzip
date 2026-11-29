## Why

The graphical program is only useful to its audience as a download that starts with a double click. The build and release pipeline produces one console program per platform today, and the graphical toolkit is several times larger than everything else in the package, so it must not be added to the console download. A program that ships as a folder of files must also never mistake its own files for archives to extract.

## What Changes

- The build command can also produce the **graphical program** for the host platform: a windowed program (no console window) named `deepunzip-gui`, as a folder on Windows and Linux and as `DeepUnzip.app` on macOS.
- The console package stays as it is and SHALL NOT contain the graphical toolkit. Building one program does not remove the other.
- Each release publishes **ten archives**: the five console archives, and five graphical archives named `deepunzip-gui-vX.Y.Z-<target>.<ext>`.
- The graphical program accepts `--self-check`: it loads the toolkit and its window without showing it and exits with code 0. The release build runs it on every target before uploading.
- On Windows, 7-Zip is started without a console window of its own, so the windowed program shows none while it works.
- The program never scans its own installation as input: the package folder, or the app bundle, is skipped wherever it lies under an input root.
- The graphical package carries the licence texts of the toolkit next to the 7-Zip notices.
- The READMEs describe both packages, list all ten downloads, and state the system requirements of the graphical package.
- The name table gains the graphical command and executable.
- This release is version 3.0.0.

Dependency order: last, after `scope-password-books` (program folder) and `add-gui-app`. `add-gui-password-books`, `add-gui-rule-editor`, `add-gui-settings` and `remove-deprecated-aliases` belong to the same release but do not block the build work.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `cross-platform-runtime`: "Platform-native standalone distribution" covers the graphical program and keeps the toolkit out of the console program; new requirements for the self-check, for 7-Zip without console windows, for never scanning the program's own installation, and for toolkit licence notices.
- `github-release-ci`: "Five native build targets" also builds and self-checks the graphical program; "Consistent version and complete downloadable assets" covers ten archives and their names.
- `project-identity`: "DeepUnzip names" adds the graphical command and executable.
- `readme-docs`: "Shared README structure" requires both packages and the graphical requirements to be documented.

## Impact

- Code: `scripts/build.py` (graphical target, one-folder mode, toolkit excluded from the console build, per-target cleaning, licence files, bundled manifest), `scripts/release.py` (packaging a folder tree with symbolic links), `scripts/publish_release.cjs`, `scripts/smoke_test.py`, `scripts/generate_icon.py`; `deepunzip/gui/app.py` (`--self-check`); `deepunzip/modules/archive_utils.py` and `deepunzip/modules/seven_zip_progress.py` (no-window flag on Windows); `deepunzip/modules/file_utils.py` (skip the program's own installation).
- CI: `.github/workflows/ci.yml` and `release.yml` (ten artifacts, self-check, the Linux display check, checksum index, job time limit).
- Documentation: Quick start, Release packages and FAQ of the five READMEs; a notices file for the toolkit licences; `AGENTS.md`, `CLAUDE.md`, `openspec/project.md`; release notes for 3.0.0.
- Tests: build-script unit tests (spec generation for both targets), packaging tests, README structure test, asset-name tests, scan-exclusion test.
