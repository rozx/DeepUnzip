## MODIFIED Requirements

### Requirement: Platform-native standalone distribution
The build command SHALL produce a standalone console program named `deepunzip` for the host platform, including only its native engine and required redistribution notices. It SHALL validate required assets before removing previous build output. The console program SHALL NOT contain the graphical toolkit.

On request the build command SHALL also produce the graphical program for the host platform: a windowed program without a console window, built as a folder that holds the executable `deepunzip-gui` and its libraries on Windows and Linux, and as `DeepUnzip.app` on macOS. It SHALL include the host's native engine and the required redistribution notices. Building one program SHALL NOT remove the built output of the other.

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
- **THEN** it SHALL produce a folder with `deepunzip-gui.exe`
- **AND** starting `deepunzip-gui.exe` SHALL NOT open a console window

#### Scenario: Graphical build on macOS
- **WHEN** the graphical build runs on a supported macOS host
- **THEN** it SHALL produce `DeepUnzip.app`

#### Scenario: Graphical build after the console build
- **GIVEN** `dist/deepunzip` was built
- **WHEN** the graphical build runs
- **THEN** `dist/deepunzip` SHALL still exist

## ADDED Requirements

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
The system SHALL NOT scan the files of its own installation as input: the folder of a one-folder package, or the macOS app bundle, wherever it lies under an input root. Other files of that input root SHALL be scanned as usual.

#### Scenario: Package unpacked inside the folder being extracted
- **GIVEN** the graphical package was unpacked to `D:\Downloads\deepunzip-gui` and `D:\Downloads` also holds `movie.7z`
- **WHEN** `D:\Downloads` is extracted with that program
- **THEN** `movie.7z` SHALL be extracted
- **AND** no file under `D:\Downloads\deepunzip-gui` SHALL be extracted, renamed, moved or deleted

#### Scenario: App bundle inside the folder being extracted
- **GIVEN** `DeepUnzip.app` is in `~/Downloads`
- **WHEN** `~/Downloads` is extracted with that app
- **THEN** no file inside `DeepUnzip.app` SHALL be changed

### Requirement: Toolkit notices in the graphical package
The graphical package SHALL include the licence texts of the graphical toolkit and a notice that names the toolkit, its version, its licence and where its source is published, in addition to the engine's notices. The toolkit's libraries SHALL be separate files in the package.

#### Scenario: Notices present
- **WHEN** the graphical package for any target is unpacked
- **THEN** it SHALL contain the toolkit's licence texts and the notice file

### Requirement: The graphical program runs on Python 3.12 or later
The graphical program SHALL run only on Python 3.12 or later, and its packages SHALL be built with such a Python. Started on an older Python it SHALL exit with code 2 before it loads the graphical toolkit, and SHALL say which Python it needs and which one it found: in one line on the standard error stream when run from source, and in a message box as well when it is a package. The console program SHALL keep supporting Python 3.11.

#### Scenario: Started from source on Python 3.11
- **WHEN** `deepunzip-gui` runs from source on Python 3.11
- **THEN** it SHALL print one line that names Python 3.12 and Python 3.11
- **AND** it SHALL exit with code 2 without loading the toolkit

#### Scenario: The toolkit and Python do not go together
- **GIVEN** a toolkit that loses a reference to `True`, `False` or `None` on every signal it emits
- **WHEN** the tests of the graphical program run
- **THEN** a test SHALL fail that names the lost references, instead of the interpreter ending later with a fatal error
