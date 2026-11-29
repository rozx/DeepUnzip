## MODIFIED Requirements

### Requirement: About
The settings page SHALL show the product name, the program version, the version of the bundled 7-Zip, the folder in which the user's files are kept (the program folder of the graphical program, see `cross-platform-runtime`) with a way to open it, and links to the project page, the issue form, the release notes and the licence, opened in the system browser.

#### Scenario: Version shown
- **WHEN** the user opens the settings page of version 3.0.0
- **THEN** the page SHALL show version 3.0.0 and the bundled 7-Zip version

#### Scenario: Where the files are
- **GIVEN** the graphical program runs on macOS for a user whose home folder is `/Users/ann`
- **WHEN** the user opens the settings page
- **THEN** the page SHALL show `/Users/ann/Library/Application Support/DeepUnzip` as the folder of `passwords.txt`, the rules file and the settings file
