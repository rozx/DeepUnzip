## 1. Tests first

- [x] 1.1 `tests/test_installation_scan.py`: a one-file program's places are its executable and its unpacked folder; a one-folder package and an app bundle stay one folder; the scan skips the executable at any depth and the unpacked folder, and takes another copy of the program.
- [x] 1.2 `tests/test_gui_self_check.py`: a one-file program passes; a program whose unpacked folder is not skipped fails.
- [x] 1.3 `tests/test_build.py`: the graphical spec is one file on Windows and Linux and a folder in an app bundle on macOS; the build leaves `dist/deepunzip-gui[.exe]` and removes an earlier folder build; the notice says how to rebuild.
- [x] 1.4 `tests/test_release.py`: the Windows and Linux graphical archives hold the one file and the notices at the top; a folder under the program's name is refused; the CI matrix names the one-file program.
- [x] 1.5 `tests/test_smoke_test.py`, `tests/test_gui_window_check.py`: the copy for the self-check is the one file; the plug-in check reads the one-file program's table of contents; the window check finds `deepunzip-gui` at the top of the archive.
- [x] 1.6 `tests/test_docs.py`: the quick start starts `deepunzip-gui.exe` and `./deepunzip-gui`, never `deepunzip-gui/deepunzip-gui`.

## 2. Implementation

- [x] 2.1 `program_folder.installation_paths`, `resolve_installation_paths`; `file_utils.read_dir` skips files and folders among them; `app._installation_problem` uses them.
- [x] 2.2 `scripts/build.py`: one-file spec on Windows and Linux, `COLLECT` and `BUNDLE` only on macOS; own outputs; report.
- [x] 2.3 `scripts/release.py`, `scripts/smoke_test.py`, `scripts/gui_window_check.sh`, `.github/workflows/ci.yml`.

## 3. Documentation

- [x] 3.1 `licenses/pyside6/NOTICE.txt`: replacing the toolkit on macOS, rebuilding on Windows and Linux.
- [x] 3.2 The five READMEs (quick start, release packages), `AGENTS.md`, `CLAUDE.md`.

## 4. Validation

- [x] 4.1 `poetry run pytest -q` with and without the `gui` group, `flake8`, `mypy` with and without the `gui` group, `black`, `deepunzip --help`.
- [x] 4.2 Linux x64: `poetry run build --gui`, `smoke_test --gui-executable`, `release package --gui`, `smoke_test --gui-package`, and `gui_window_check.sh` with `libxkbcommon-x11` and `libxcb-cursor` hidden from the system: the main window appears.
- [x] 4.3 `openspec validate gui-one-file-package --strict`.
