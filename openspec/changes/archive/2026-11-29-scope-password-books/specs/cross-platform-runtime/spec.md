## ADDED Requirements

### Requirement: Program folder for user files
The system SHALL keep the files a user owns and edits (the global password book, and other such files that later requirements name) in one folder, the **program folder**:

- for a release package, the folder of the executable;
- for a program that runs from a macOS app bundle, the folder that contains the app bundle, and never a folder inside the bundle;
- for a source run, the repository root.

It SHALL NOT use the current working directory or the temporary folder a packaged program unpacks itself into. Files in the program folder that the tool owns SHALL NOT be scanned as input when the program folder is an input root.

#### Scenario: Release package
- **WHEN** `D:\tools\deepunzip.exe` learns a password
- **THEN** `D:\tools\passwords.txt` SHALL hold it

#### Scenario: Started from another folder
- **WHEN** the program in `D:\tools` is started with `E:\work` as the current folder
- **THEN** the global book SHALL still be `D:\tools\passwords.txt`

#### Scenario: macOS app bundle
- **GIVEN** an app bundle of the program is in `~/Apps`
- **WHEN** a typed password is saved to the global book
- **THEN** `~/Apps/passwords.txt` SHALL hold it
- **AND** nothing SHALL be written inside the app bundle
