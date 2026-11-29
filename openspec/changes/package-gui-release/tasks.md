## 0. Preconditions

- [ ] 0.1 `scope-password-books` (program folder helper) and `add-gui-app` are implemented and archived; revalidate this change against the canonical specs if they changed.
- [ ] 0.2 The release is version 3.0.0 on branch `release/v3.0.0`; `remove-deprecated-aliases` is part of the same release.

## 1. Tests first

- [x] 1.1 Build script: the console spec has the toolkit in `excludes` and in no script or hidden import; the graphical spec is windowed, one-folder, with the engine, its licence, the toolkit notices and `7z/manifest.json`.
- [x] 1.2 Build script: missing engine, licence or toolkit notice fails before previous output is removed; each target cleans only its own output.
- [x] 1.3 Scan: with the program folder of a one-folder package (and an app bundle) placed under the input root, `read_dir` returns none of its files and still returns the root's other files.
- [x] 1.4 7-Zip runners pass the no-window creation flag on Windows and no flag elsewhere.
- [x] 1.5 `--self-check`: exit 0 on the offscreen platform (skipped without PySide6); exit 2 with the reason in the report file when the engine cannot be found; works when the standard error stream is missing.
- [x] 1.6 Release packaging of a folder tree: nested files, symbolic links kept as links, file modes kept; archive layout per target as in design D2.
- [x] 1.7 Release scripts: ten asset names, contents per target, `SHA256SUMS` lists ten, nine assets block publication (update `tests/test_release.py` and `tests/test_publish_release.py`).
- [x] 1.8 README structure test: Release packages lists both downloads for each target in all five files.

## 2. Build

- [x] 2.1 `scripts/build.py`: `--gui` target (one-folder, windowed, app bundle on macOS), toolkit in the console spec's `excludes`, per-target cleaning, `7z/manifest.json` as bundled data of the graphical program.
- [x] 2.2 Icons: generate an `.icns` for the app bundle from the existing icon source (`scripts/generate_icon.py`).
- [x] 2.3 Toolkit licence texts and notice file in the repository and in the graphical package.
- [x] 2.4 `deepunzip/gui/app.py`: `--self-check`, `--self-check-report`; message box for start-up errors.
- [x] 2.5 `archive_utils.py` / `seven_zip_progress.py` (and the cancellable runner): no-window creation flag on Windows.
- [x] 2.6 `file_utils.read_dir`: skip the program's own installation by path.

## 3. CI and release

- [x] 3.1 `ci.yml` full build: install the `gui` group on all five targets; after the console steps, build the graphical program, run the packaged self-check and read its report, upload the graphical artifact; matrix entries name both executables; raise the job time limit if the measured time needs it. (Not measured yet: the limit stays at 30 minutes until the first full build, task 5.2.)
- [ ] 3.2 Linux x64: start the graphical package under a virtual display in a clean container and require the main window.
- [x] 3.3 `scripts/smoke_test.py`: accept the graphical program for the self-check step.
- [x] 3.4 `scripts/release.py` (tree packaging), `scripts/publish_release.cjs`, `release.yml`: ten assets, checksum index, block on a missing asset.
- [ ] 3.5 Record each package's download size in the release notes.

## 4. Documentation

- [x] 4.1 Five READMEs: Quick start for both packages, ten downloads, FAQ with the graphical requirements (macOS 14 or later; the measured glibc minimum on Linux x64 and ARM64) and the macOS quarantine step for the app.
- [x] 4.2 `AGENTS.md` (build targets, the program folder rule including the app bundle, the self-scan exclusion), `CLAUDE.md`, `openspec/project.md`.
- [ ] 4.3 Release notes for 3.0.0: the graphical program, its packages, and every breaking change of the release.

## 5. Validation

- [x] 5.1 `poetry run pytest -q`, `flake8`, `mypy`, `black`, `deepunzip --help`.
- [ ] 5.2 Manual full build on all five targets; each graphical artifact passes `--self-check`; record the build time.
- [ ] 5.3 Read the highest glibc symbol version needed by the packaged libraries on both Linux targets and put it in the README.
- [ ] 5.4 Manual start by double click on Windows 11 and macOS 14 or later, from a freshly downloaded archive unpacked inside the Downloads folder: the window opens, no console window appears on Windows, extracting Downloads leaves the program intact, `passwords.txt` appears in the program folder (beside the app on macOS).
- [ ] 5.5 Compare console archive sizes with the previous release: no growth from the toolkit.
- [x] 5.6 `openspec validate package-gui-release --strict`.
- [x] 5.7 Python 3.12 or later for the graphical program (design D8): toolkit marker in `pyproject.toml`, the start refuses an older Python, CI tests and builds on 3.13, the reference-count test.
