## Context

`scripts/build.py` generates a PyInstaller spec for one console program (`console=True`, one file) that bundles the host's 7-Zip engine, its licence and `cloaked_file_rules.json`. Each run deletes `dist/` first and then checks for `dist/deepunzip[.exe]`. The full build in `.github/workflows/ci.yml` runs on five native runners (`windows-2025`, `macos-15-intel`, `macos-15`, `ubuntu-24.04`, `ubuntu-24.04-arm`) with one `executable` per matrix entry and a 30-minute limit, runs the tests and a smoke test against the source and the standalone program, and uploads one archive per target. `scripts/release.py` builds each archive from a flat list of single files and requires each to be a file. The release workflow publishes five archives and `SHA256SUMS`; the number five and the asset names are fixed in `scripts/release.py`, `scripts/publish_release.cjs` and their tests.

The engine starts 7-Zip with `subprocess.run` and `subprocess.Popen` without creation flags. A windowed Windows program has no console, so each console child it starts opens a console window of its own unless told not to.

A one-folder PyInstaller build keeps its libraries in an `_internal` folder next to the executable, including `base_library.zip`; in a macOS app bundle the same files are under `Contents/Frameworks` and `Contents/Resources`, linked to each other with symbolic links. The engine classifies `base_library.zip` as an archive. A user who unpacks the package into the Downloads folder and then queues Downloads would have the program extract, and then recycle, part of itself.

The engine path is resolved from PyInstaller's unpack folder, which also works in a one-folder build and in an app bundle. The program folder for user files is defined by `scope-password-books`, including the app-bundle case.

PySide6-Essentials 6.12.0 wheels: Windows x64 78 MB, macOS universal (macOS 14+) 111 MB, Linux x64 (glibc 2.34) 80 MB, Linux ARM64 (glibc 2.39) 80 MB. All five runners meet these minimums. Qt for Python is licensed under LGPLv3. The repository has an `.ico` and a `.png` icon and no `.icns`.

The owner has set the version of this release to 3.0.0.

## Goals / Non-Goals

**Goals:**
- A graphical download per target that starts by double click.
- The console download unchanged in content and size.
- A release that cannot be published when a graphical package does not start.
- A program that never treats its own files as input.

**Non-Goals:**
- Code signing or notarization (neither exists for the console program).
- Installers, `.dmg` images, or package-manager entries.
- A Windows ARM64 target.

## Decisions

### D1. Two programs, two packages
The console build lists the toolkit in PyInstaller's `excludes`, and a build test checks that the generated console spec has the toolkit in `excludes` and in none of its scripts or hidden imports. The graphical build is a separate target of the same script (`poetry run build --gui`).

Each target cleans only its own output, so building one does not delete the other. In CI the order per runner is: console build, console smoke test, console package, then graphical build, self-check, graphical package.

Alternative considered: one package with both programs. Rejected: it would multiply the console download size for users who script it.

### D2. One-folder graphical build
The graphical program is built in one-folder mode: a folder holding the executable and the toolkit's libraries (inside `DeepUnzip.app` on macOS). A one-file build would unpack the whole toolkit to a temporary folder on every start, which makes start-up slow, and it would make the toolkit's libraries harder to replace, which the LGPL expects to remain possible.

Archive layout: Windows and Linux archives contain one top-level folder `deepunzip-gui/` with `deepunzip-gui.exe` or `deepunzip-gui`, its `_internal` folder, and the licence and notice files. The macOS archive contains `DeepUnzip.app` and, beside it, the licence and notice files. The packaging code walks a folder tree, keeps symbolic links as links, and keeps file modes.

### D3. Windowed program
The graphical program is built without a console window, and on Windows every 7-Zip child process is started with the "no window" creation flag, in both existing runners and in the cancellable runner of `add-run-control`. The flag is harmless for the console program.

An error before the window exists (toolkit failed to load, engine missing) is shown in a native message box and returned as exit code 2.

### D4. Self-check
`deepunzip-gui --self-check` creates the application on the toolkit's offscreen platform, builds the main window, checks that the bundled 7-Zip engine resolves, and exits 0 without showing anything. On failure it prints the reason and exits 2; because a windowed Windows program may have no standard error stream, it also writes the reason to the file named by `--self-check-report` when that option is given, and the CI step reads that file. The release build runs the self-check against the packaged program on each target.

The offscreen platform does not prove that the real display plug-in loads on a user's Linux desktop. One extra check runs on the Linux x64 runner: the package is started under a virtual display in a clean container image and must reach its main window.

### D5. The program never scans itself
The scan of an input root skips the program's own installation: the folder of a one-folder package, or the app bundle. It is skipped by path, wherever it lies under the root. The console one-file program is a single executable, which the engine already does not treat as an archive.

Alternative considered: refuse a root that contains the program. Rejected: "extract my Downloads folder" is the most common use, and the program is often there.

### D6. Asset names and checksums
Console assets keep their names. Graphical assets: `deepunzip-gui-vX.Y.Z-<target>.zip` on Windows, `.tar.gz` elsewhere, with the same five `<target>` values. `SHA256SUMS` lists all ten. CI artifact names keep the `package-` prefix the release workflow downloads by.

### D7. Notices and bundled data
The graphical package includes the toolkit's licence texts and a notice file that names the toolkit, its version, its licence and where its source is published, beside the 7-Zip licence. The graphical bundle also contains `7z/manifest.json`, which the settings page reads for the 7-Zip version.

### D8. One Python, 3.13
Found while implementing this change: on Python 3.11, PySide6's Linux packages (6.9 to 6.12 tried) give back a reference they do not hold: to `True` for every signal emitted from Python, to `None` for every slot Qt calls and for every `property()` of a name that is not set. After some thousand calls the count reaches zero and the interpreter stops with a fatal error (`bool_dealloc`), in CI only at exit after every test had passed. The same packages on Python 3.12 and 3.13, and on macOS with 3.11, lose nothing; from 3.12 on these objects are immortal. A long extraction emits a signal per progress update, so a Linux package built on 3.11 would crash for users.

The graphical program therefore needs 3.12 or later. The owner then chose one version for everything rather than two: the project requires Python 3.13, the type check targets it, the graphical program refuses an older Python before it loads the toolkit, and every CI job and every package (console and graphical) uses 3.13. 3.0.0 is a major release, every package already carried 3.13, and two versions had already hidden this defect once. A test counts the references around a few hundred calls so that a toolkit and Python that do not go together fail by name, and another holds the project, the type check, the start check and the workflows to the one version. The Windows packages were not measured; on 3.13 the defect cannot do harm.

## Risks / Trade-offs

- [macOS runs an unsigned, quarantined app from a randomised read-only location, so the program folder is not where the user put the app] → the README already tells users to remove the quarantine attribute; the FAQ repeats it for the app, and the settings page shows the program folder in use. If this proves too fragile, move user files to a per-user folder on macOS in a follow-up change.
- [Release build time roughly doubles and the job limit is 30 minutes] → measured in the first full build; the limit is raised in the same change if needed.
- [Actual download size is unknown until built] → measured in the first full build and stated in the release notes.
- [The packaged Python library may need a newer glibc than the toolkit's stated minimum, because builds run on Ubuntu 24.04] → the highest glibc symbol version of the packaged libraries is read in validation, and the README states that value.
- [A toolkit update raises the minimum system versions] → the toolkit version is pinned; the README states the minimums for that version.

## Migration Plan

1. Land the build target, the self-check and the scan exclusion; run the manual full build.
2. Switch the release workflow to ten assets in the same change, so a release is never published with a partial set.
3. Roll back by reverting this change; console releases are unaffected.

## Open Questions

- Should the READMEs show a screenshot of the window? The existing requirement covers only generated terminal screenshots. A generated window screenshot (rendered offscreen from recorded events) would be a separate change to `readme-docs`.
