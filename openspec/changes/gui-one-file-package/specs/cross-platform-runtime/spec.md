## MODIFIED Requirements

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
