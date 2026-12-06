# cross-platform-runtime Specification

## Purpose
Provide offline archive extraction and standalone command-line distribution using native 7-Zip engines on supported Windows, macOS, and Linux systems.

## Requirements

### Requirement: Native offline archive engine
The system SHALL bundle official 7-Zip 26.03 for Windows x64, macOS x64/ARM64, and Linux x64/ARM64 and automatically select the compatible engine without network access or a system installation. Existing explicit executable-path overrides SHALL remain supported.

#### Scenario: Source and standalone execution
- **WHEN** the application lists or extracts an archive on a supported platform from any working directory
- **THEN** it SHALL use the matching bundled native engine in both source and standalone execution
- **AND** password, multipart, nested extraction, and source retention behavior SHALL be preserved

#### Scenario: Explicit executable override
- **WHEN** a caller supplies an executable file path
- **THEN** listing and extraction SHALL use that file instead of the bundled default

### Requirement: Engine errors precede CLI file mutations
The CLI SHALL report an actionable error and exit with code 2 before modifying input files when its bundled engine is missing, lacks execute permission, lacks required companion files, or the platform is unsupported. Help and version SHALL remain available without an engine.

#### Scenario: Missing or unusable engine
- **WHEN** extraction is requested with an unavailable engine
- **THEN** input names and contents SHALL remain unchanged
- **AND** the CLI SHALL identify the engine or platform problem
- **AND** an interactive frozen Windows invocation SHALL pause so the error remains readable, then exit with code 2

### Requirement: Platform-native standalone distribution
The build command SHALL produce a standalone console program named `deepunzip` for the host platform, including only its native engine and required redistribution notices. It SHALL validate required assets before removing previous build output. The console program SHALL NOT contain the graphical toolkit.

On request the build command SHALL also produce the graphical program for the host platform: a windowed program without a console window, built as one executable file `deepunzip-gui` that holds its libraries on Windows and Linux, and as `DeepUnzip.app` on macOS. It SHALL include the host's native engine and the required redistribution notices. Building one program SHALL NOT remove the built output of the other.

#### Scenario: Building on macOS or Linux
- **WHEN** the build command runs on a supported macOS or Linux host
- **THEN** it SHALL produce `dist/deepunzip` with an executable bundled engine

#### Scenario: Building on Windows
- **WHEN** the build command runs on Windows x64
- **THEN** it SHALL produce `dist/deepunzip.exe` with the updated engine and its DLL

#### Scenario: Incomplete build inputs
- **WHEN** a required engine file or license is missing
- **THEN** the build SHALL fail clearly without deleting existing output

#### Scenario: Console build without the toolkit
- **WHEN** the console program is built in an environment that has the graphical toolkit installed
- **THEN** the console program SHALL NOT contain any module of the toolkit

#### Scenario: Graphical build on Windows
- **WHEN** the graphical build runs on Windows x64
- **THEN** it SHALL produce the one file `dist/deepunzip-gui.exe`
- **AND** starting `deepunzip-gui.exe` SHALL NOT open a console window

#### Scenario: Graphical build on Linux
- **WHEN** the graphical build runs on a supported Linux host
- **THEN** it SHALL produce the one file `dist/deepunzip-gui`
- **AND** that file SHALL start the program when it is copied alone to another folder

#### Scenario: Graphical build on macOS
- **WHEN** the graphical build runs on a supported macOS host
- **THEN** it SHALL produce `DeepUnzip.app`

#### Scenario: Graphical build after the console build
- **GIVEN** `dist/deepunzip` was built
- **WHEN** the graphical build runs
- **THEN** `dist/deepunzip` SHALL still exist

### Requirement: Terminal-compatible exit
Standalone programs SHALL pause on exit only for interactive Windows terminals, and never when `--json` is set. The pause SHALL NOT change the exit code.

#### Scenario: POSIX or redirected invocation
- **WHEN** a macOS/Linux standalone command completes or Windows stdin or stdout is redirected
- **THEN** the application SHALL exit without requesting an additional Enter key

#### Scenario: JSON mode in an interactive Windows terminal
- **WHEN** the frozen Windows program runs with `--json` in an interactive terminal
- **THEN** it SHALL exit without requesting an additional Enter key

#### Scenario: Windows output uses a legacy code page
- **WHEN** Windows stdout or stderr is redirected to a pipe or file under a legacy encoding such as GBK
- **THEN** the CLI SHALL emit UTF-8 output without an encoding error for Chinese text or emoji
- **AND** both source and standalone invocations SHALL support this behavior without requiring Python environment variables

### Requirement: Program folder for user files
The system SHALL keep the files a user owns and edits (the global password book, and other such files that later requirements name) in one folder, the **program folder**:

- for the console program from a release package, the folder of the executable;
- for the console program from a source run, the repository root;
- for the graphical program, packaged or run from source, a folder of the user who runs it: `~/Library/Application Support/DeepUnzip` on macOS, `%APPDATA%\DeepUnzip` on Windows, and `$XDG_CONFIG_HOME/deepunzip` elsewhere, or `~/.config/deepunzip` when `XDG_CONFIG_HOME` is not set to an absolute path.

It SHALL NOT use the current working directory, the temporary folder a packaged program unpacks itself into, or a folder inside a macOS app bundle. Starting a program SHALL NOT create the program folder; the first file saved into it SHALL create it when it is missing. Files in the program folder that the tool owns SHALL NOT be scanned as input when the program folder is an input root.

#### Scenario: Release package
- **WHEN** `D:\tools\deepunzip.exe` learns a password
- **THEN** `D:\tools\passwords.txt` SHALL hold it

#### Scenario: Started from another folder
- **WHEN** the program in `D:\tools` is started with `E:\work` as the current folder
- **THEN** the global book SHALL still be `D:\tools\passwords.txt`

#### Scenario: macOS app bundle
- **GIVEN** `DeepUnzip.app` is in `/Applications` and is run by a user whose home folder is `/Users/ann`
- **WHEN** a typed password is saved to the global book
- **THEN** `/Users/ann/Library/Application Support/DeepUnzip/passwords.txt` SHALL hold it
- **AND** nothing SHALL be written inside the app bundle or into `/Applications`

#### Scenario: Graphical program on Windows
- **GIVEN** `APPDATA` is `C:\Users\ann\AppData\Roaming`
- **WHEN** the graphical program in `C:\Program Files\deepunzip-gui` saves its settings
- **THEN** `C:\Users\ann\AppData\Roaming\DeepUnzip\deepunzip-gui-settings.json` SHALL hold them

#### Scenario: First save
- **GIVEN** the per-user folder does not exist
- **WHEN** the graphical program starts and closes without saving anything
- **THEN** the folder SHALL still not exist
- **AND** the first password saved afterwards SHALL create it

#### Scenario: The console program keeps its folder
- **GIVEN** the console program in `D:\tools` and the graphical program run by the same user
- **WHEN** each learns a password
- **THEN** the console program's password SHALL be in `D:\tools\passwords.txt`
- **AND** the graphical program's password SHALL be in its per-user folder

### Requirement: Graphical program self-check
The graphical program SHALL accept `--self-check`. With it the program SHALL load the graphical toolkit, build its main window without showing it, confirm that the bundled engine can be found, and exit with code 0. When any of these fails it SHALL exit with code 2 and SHALL report the reason on the standard error stream when there is one, and in the file named by `--self-check-report` when that option is given. Without `--self-check`, an error before the window exists SHALL be shown in a message box and the program SHALL exit with code 2.

#### Scenario: Healthy package
- **WHEN** a packaged `deepunzip-gui --self-check` runs on a machine without a display
- **THEN** it SHALL exit with code 0 and show no window

#### Scenario: Engine missing
- **WHEN** `deepunzip-gui --self-check --self-check-report report.txt` runs and the bundled engine cannot be found
- **THEN** `report.txt` SHALL hold the reason
- **AND** the exit code SHALL be 2

### Requirement: No console windows from a windowed program
On Windows, the system SHALL start every 7-Zip process without a console window of its own, so that the graphical program shows no console window at any time while it extracts.

#### Scenario: Extraction in the graphical program on Windows
- **WHEN** the graphical program extracts a folder with many archives on Windows
- **THEN** no console window SHALL appear

### Requirement: Never scan the program's own installation
The system SHALL NOT scan the files of its own installation as input: the folder of a one-folder package, or the macOS app bundle, wherever it lies under an input root; for a one-file program, its own executable file and the folder it unpacked itself into. Other files of that input root SHALL be scanned as usual.

#### Scenario: Package unpacked inside the folder being extracted
- **GIVEN** a one-folder package was unpacked to `D:\Downloads\deepunzip-gui` and `D:\Downloads` also holds `movie.7z`
- **WHEN** `D:\Downloads` is extracted with that program
- **THEN** `movie.7z` SHALL be extracted
- **AND** no file under `D:\Downloads\deepunzip-gui` SHALL be extracted, renamed, moved or deleted

#### Scenario: App bundle inside the folder being extracted
- **GIVEN** `DeepUnzip.app` is in `~/Downloads`
- **WHEN** `~/Downloads` is extracted with that app
- **THEN** no file inside `DeepUnzip.app` SHALL be changed

#### Scenario: One-file program inside the folder being extracted
- **GIVEN** `deepunzip-gui.exe` is in `D:\Downloads` with `movie.7z`
- **WHEN** `D:\Downloads` is extracted with that program
- **THEN** `movie.7z` SHALL be extracted
- **AND** `deepunzip-gui.exe` SHALL NOT be extracted, renamed, moved or deleted

#### Scenario: Temporary folder being extracted
- **GIVEN** a one-file program unpacked itself into a folder inside the temporary folder
- **WHEN** the temporary folder is extracted with that program
- **THEN** no file of the folder it unpacked itself into SHALL be extracted, renamed, moved or deleted

### Requirement: Toolkit notices in the graphical package
The graphical package SHALL include the licence texts of the graphical toolkit and a notice that names the toolkit, its version, its licence and where its source is published, in addition to the engine's notices. The notice SHALL say how a user can use a modified version of the toolkit: on macOS by replacing the toolkit's libraries, which SHALL be separate files in the app bundle; on Windows and Linux by rebuilding the program from its published source with the published build command.

#### Scenario: Notices present
- **WHEN** the graphical package for any target is unpacked
- **THEN** it SHALL contain the toolkit's licence texts and the notice file

### Requirement: One Python version, 3.13
The project SHALL require Python 3.13 or later, and its continuous integration and every package, console and graphical, SHALL use Python 3.13. The graphical program started on an older Python SHALL exit with code 2 before it loads the graphical toolkit, and SHALL say which Python it needs and which one it found: in one line on the standard error stream when run from source, and in a message box as well when it is a package.

#### Scenario: Started from source on an older Python
- **WHEN** `deepunzip-gui` runs from source on Python 3.12
- **THEN** it SHALL print one line that names Python 3.13 and Python 3.12
- **AND** it SHALL exit with code 2 without loading the toolkit

#### Scenario: The toolkit and Python do not go together
- **GIVEN** a toolkit that loses a reference to `True`, `False` or `None` on every signal it emits
- **WHEN** the tests of the graphical program run
- **THEN** a test SHALL fail that names the lost references, instead of the interpreter ending later with a fatal error
