## MODIFIED Requirements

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

#### Scenario: Graphical program in the Applications folder
- **GIVEN** `DeepUnzip.app` is in `/Applications` and is run by a user whose home folder is `/Users/ann`
- **WHEN** a typed password is saved to the global book
- **THEN** `/Users/ann/Library/Application Support/DeepUnzip/passwords.txt` SHALL hold it
- **AND** nothing SHALL be written into `/Applications`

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
