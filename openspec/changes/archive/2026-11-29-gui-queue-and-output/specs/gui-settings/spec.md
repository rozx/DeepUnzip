## MODIFIED Requirements

### Requirement: Settings page with the engine's existing choices
The window SHALL have a settings page that offers exactly these choices:

- the language: follow the system, or one of English, Simplified Chinese, Traditional Chinese, Japanese and Korean;
- what happens to source files that were extracted: move them to the recycle bin, which is the default, or delete them permanently;
- where extracted files go by default: into each input folder (`unzipped`), which is the default, or into a folder the user picks, in which each input folder gets a folder of its own.

Choosing permanent deletion SHALL ask for confirmation once. Choosing a default folder SHALL let the user pick it; a pick that is cancelled SHALL leave the choice as it was.

#### Scenario: Defaults
- **WHEN** the graphical program starts for the first time
- **THEN** the language choice SHALL be "follow the system"
- **AND** the deletion choice SHALL be the recycle bin
- **AND** extracted files SHALL go into each input folder

#### Scenario: Permanent deletion
- **WHEN** the user chooses permanent deletion
- **THEN** the window SHALL ask for confirmation before the choice is stored

#### Scenario: Default folder
- **WHEN** the user chooses one folder for extracted files and picks `E:\out`
- **THEN** the choice SHALL be stored
- **AND** a waiting entry for `D:\mods` without a chosen folder SHALL show `E:\out\mods`
