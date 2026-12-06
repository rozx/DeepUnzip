## Why

The graphical program for Windows and Linux ships as a folder: the executable and an `_internal/` folder of libraries that must stay beside it. Users expect a program they can download, move and start as one file, as the console program already is. The owner chose (2026-12-06) to make the graphical program for Windows and Linux one file and to keep `DeepUnzip.app` on macOS, where an app bundle is already one item for the user.

## What Changes

- On Windows and Linux, `poetry run build --gui` builds the graphical program as **one file**: `dist/deepunzip-gui[.exe]`, holding Python, the toolkit, the engine and the bundled data. It unpacks itself into a temporary folder at each start. macOS is unchanged: `dist/DeepUnzip.app`.
- The graphical archives for Windows and Linux hold `deepunzip-gui[.exe]` and the notices at the top level, like the console archives. Asset names and the count of ten are unchanged.
- **Never scan the program's own installation** also covers a one-file program, the console program included: its own executable file and the folder it unpacked itself into are skipped by the scan. The self-check accepts a one-file program.
- The release check that the archive carries the desktop's window plug-in looks inside the one-file executable on Windows and Linux.
- The toolkit's notice no longer says its libraries are separate files on Windows and Linux: it says how to rebuild the program with a modified toolkit from the published source and build script, as LGPL-3.0 section 4 allows.
- READMEs, `AGENTS.md`, `CLAUDE.md` describe the one-file package.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `cross-platform-runtime`: "Platform-native standalone distribution" (graphical program one file on Windows and Linux), "Never scan the program's own installation" (one-file programs), "Toolkit notices in the graphical package" (replacement by rebuilding).
- `github-release-ci`: "Consistent version and complete downloadable assets" (graphical archive content on Windows and Linux).

## Impact

- Code: `scripts/build.py`, `scripts/release.py`, `scripts/smoke_test.py`, `scripts/gui_window_check.sh`; `deepunzip/modules/program_folder.py`, `deepunzip/modules/file_utils.py`, `deepunzip/gui/app.py`.
- CI: `.github/workflows/ci.yml` (the path of the built graphical program).
- Documentation: `licenses/pyside6/NOTICE.txt`, the five READMEs, `AGENTS.md`, `CLAUDE.md`.
- Trade-offs accepted: start-up is slower (measured on Linux x64: self-check 1.1 s instead of 0.5 s; Windows with an anti-virus scan is expected to be slower), each start unpacks about 180 MB into the temporary folder, and one-file executables are more often flagged by anti-virus programs. The download size is about the same (72 MB on Linux x64).
