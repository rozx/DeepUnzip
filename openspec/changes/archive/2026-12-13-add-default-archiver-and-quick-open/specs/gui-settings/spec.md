## MODIFIED Requirements

### Requirement: Settings page with the engine's existing choices
The window SHALL have a settings page that offers:

- the language: follow the system, or one of English, Simplified Chinese, Traditional Chinese, Japanese and Korean;
- what happens to source files that were extracted: move them to the recycle bin, which is the default, or delete them permanently;
- where extracted files go by default: into each input folder (`unzipped`), which is the default, or into a folder the user picks, in which each input folder gets a folder of its own;
- quick-open behavior when archives are opened from the operating system: whether to start extracting automatically (off by default) and whether to close the window automatically when automatic extraction finishes without issues (off by default);
- default archiver registration for common archive formats (`.zip`, `.7z`, `.rar`, `.tar`, `.gz / .tgz`, `.bz2 / .tbz2`, `.xz / .txz`, excluding disk images `.iso`, `.img`, `.bin`), showing each format's current default status and letting the user select formats to set DeepUnzip as the default extractor or unset/restore the previous default on macOS, Windows, and Linux.

Choosing permanent deletion SHALL ask for confirmation once. Choosing a default folder SHALL let the user pick it; a pick that is cancelled SHALL leave the choice as it was.

#### Scenario: Defaults
- **WHEN** the graphical program starts for the first time
- **THEN** the language choice SHALL be "follow the system"
- **AND** the deletion choice SHALL be the recycle bin
- **AND** extracted files SHALL go into each input folder
- **AND** automatic extraction on open and automatic close SHALL both be off

#### Scenario: Permanent deletion
- **WHEN** the user chooses permanent deletion
- **THEN** the window SHALL ask for confirmation before the choice is stored

#### Scenario: Default folder
- **WHEN** the user chooses one folder for extracted files and picks `E:\out`
- **THEN** the choice SHALL be stored
- **AND** a waiting entry for `D:\mods` without a chosen folder SHALL show `E:\out\mods`

## ADDED Requirements

### Requirement: Set and unset DeepUnzip as the default archive extractor
On macOS, Windows, and Linux, the Settings page SHALL show whether DeepUnzip is currently the default handler for each of the seven common archive format groups and SHALL allow setting or unsetting selected formats without requiring administrator privileges when running as a packaged application.

- On macOS, `DeepUnzip.app` SHALL declare the supported archive document types with `LSHandlerRank: Alternate` and imported type declarations so installing the app never hijacks defaults; setting or unsetting SHALL update Launch Services role handlers and restore previously recorded defaults (or the system archive utility / another installed handler) when unset.
- On Windows, setting SHALL register per-user file associations under `HKCU` (`Capabilities`, `RegisteredApplications`, `OpenWithProgids`, and unclaimed extension defaults), notify Explorer, and open Windows Default Apps settings for DeepUnzip when existing `UserChoice` entries require user confirmation; unsetting SHALL remove DeepUnzip's per-user registry entries and restore previously recorded `HKCU` defaults.
- On Linux, setting SHALL install a per-user `.desktop` file (with icon) and update `[Default Applications]` in `mimeapps.list` while preserving unrelated entries; unsetting SHALL restore previously recorded defaults or remove DeepUnzip's overrides and remove the `.desktop` entry when no formats remain.
- In a non-packaged source run, the page SHALL display current status read-only and explain that system registration requires the packaged application.

#### Scenario: Set and unset default formats on Linux
- **GIVEN** the packaged graphical program runs on Linux
- **WHEN** the user selects `.zip` and `.7z` and clicks Set as default
- **THEN** `deepunzip-gui.desktop` SHALL be written and `mimeapps.list` SHALL assign `application/zip` and `application/x-7z-compressed` to it
- **WHEN** the user then clicks Unset default for those formats
- **THEN** previous handlers in `mimeapps.list` SHALL be restored and `deepunzip-gui.desktop` SHALL be removed

#### Scenario: Windows extension owned by UserChoice
- **GIVEN** the packaged graphical program runs on Windows where `.zip` already has a `UserChoice` pointing to Explorer
- **WHEN** the user selects `.zip` and `.7z` and clicks Set as default
- **THEN** DeepUnzip SHALL register both in `HKCU`, take over unclaimed `.7z` immediately, and open Windows Default Apps settings for DeepUnzip so the user can confirm `.zip`

#### Scenario: Source run stays read-only
- **GIVEN** the graphical program runs from source
- **WHEN** the user opens the Settings page
- **THEN** the default archiver Set and Unset actions SHALL be disabled with a note explaining that the packaged application is required
