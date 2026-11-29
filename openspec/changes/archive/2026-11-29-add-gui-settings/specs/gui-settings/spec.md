## ADDED Requirements

### Requirement: Settings page with the engine's existing choices
The window SHALL have a settings page that offers exactly these choices:

- the language: follow the system, or one of English, Simplified Chinese, Traditional Chinese, Japanese and Korean;
- what happens to source files that were extracted: move them to the recycle bin, which is the default, or delete them permanently.

Choosing permanent deletion SHALL ask for confirmation once.

#### Scenario: Defaults
- **WHEN** the graphical program starts for the first time
- **THEN** the language choice SHALL be "follow the system"
- **AND** the deletion choice SHALL be the recycle bin

#### Scenario: Permanent deletion
- **WHEN** the user chooses permanent deletion
- **THEN** the window SHALL ask for confirmation before the choice is stored

### Requirement: Remember the choices in the program folder
The graphical program SHALL store its choices in `deepunzip-gui-settings.json` in the program folder (see `cross-platform-runtime`), SHALL load them at startup, and SHALL NOT scan that file as input. A missing file, a file that is not valid JSON, or an unknown value for a choice SHALL give the default for the affected choices and SHALL NOT stop the program. A choice that cannot be saved SHALL be reported and SHALL still apply until the program closes. The console program SHALL NOT read this file.

#### Scenario: Remembered after restart
- **GIVEN** the user chose Japanese and permanent deletion
- **WHEN** the graphical program is started again
- **THEN** the settings page SHALL show Japanese and permanent deletion

#### Scenario: Damaged file
- **GIVEN** `deepunzip-gui-settings.json` is not valid JSON
- **WHEN** the graphical program starts
- **THEN** it SHALL start with the default choices

#### Scenario: Console program ignores the file
- **GIVEN** the settings file says permanent deletion
- **WHEN** `deepunzip D:\a` runs without `--permanent-delete`
- **THEN** extracted source files SHALL go to the recycle bin

### Requirement: When a changed choice takes effect
A changed language SHALL apply the next time the graphical program starts, and the page SHALL say so. A changed deletion choice SHALL apply to roots that start after the change; a root that is running SHALL keep the choice it started with.

#### Scenario: Change deletion during a run
- **GIVEN** `D:\a` started with the recycle bin and `E:\b` is waiting
- **WHEN** the user chooses permanent deletion while `D:\a` runs
- **THEN** sources of `D:\a` SHALL go to the recycle bin
- **AND** sources of `E:\b` SHALL be deleted permanently when it runs

### Requirement: About
The settings page SHALL show the product name, the program version, the version of the bundled 7-Zip, the program folder in which the user's files are kept with a way to open it, and links to the project page, the issue form, the release notes and the licence, opened in the system browser.

#### Scenario: Version shown
- **WHEN** the user opens the settings page of version 3.0.0
- **THEN** the page SHALL show version 3.0.0 and the bundled 7-Zip version

#### Scenario: Where the files are
- **GIVEN** the program runs from `D:\tools\deepunzip-gui`
- **WHEN** the user opens the settings page
- **THEN** the page SHALL show `D:\tools\deepunzip-gui` as the folder of `passwords.txt`, the rules file and the settings file
