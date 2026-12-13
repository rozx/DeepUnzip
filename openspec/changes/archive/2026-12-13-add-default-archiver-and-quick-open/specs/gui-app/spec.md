## MODIFIED Requirements

### Requirement: Extraction starts only on request
By default, the window SHALL start extraction only when the user asks for it. Starting SHALL run the entries that are waiting at that moment, one after another in queue order. An entry added manually (by dropping on the window or through the folder/file choosers) SHALL stay waiting until the user starts again.

When the user enables automatic extraction on open in Settings, paths delivered from the operating system (program arguments, `--open`, macOS file-open events, or forwarded from another instance) SHALL be queued and extraction SHALL start automatically (immediately when idle, or once the running batch finishes unless it was cancelled).

When the user also enables automatic close after extraction in Settings, and the program was launched specifically for opened files without subsequent manual interaction, the window SHALL close automatically once all opened entries finish cleanly with no unresolved items, no failures, no cancellations, no missing paths, and no remaining waiting entries. If any entry has unresolved items, fails, is cancelled, or a path was missing, or if the window was already open before files arrived, the window SHALL stay open.

#### Scenario: Review before start
- **GIVEN** automatic extraction on open is off (the default) and two waiting entries
- **WHEN** the user has not pressed Start
- **THEN** no input file SHALL be renamed, moved or extracted, and no work directory SHALL exist

#### Scenario: Added during a run
- **GIVEN** the queue is running
- **WHEN** the user adds `F:\c` manually
- **THEN** `F:\c` SHALL be waiting after the running batch has finished
- **AND** the user SHALL be able to start it

#### Scenario: Double-click archive with auto-extract and auto-close enabled
- **GIVEN** automatic extraction on open and automatic close are enabled
- **WHEN** the program is launched with an archive path and extraction resolves every item cleanly
- **THEN** extraction SHALL start automatically
- **AND** the window SHALL close automatically when the batch finishes

#### Scenario: Unresolved item keeps the window open
- **GIVEN** automatic extraction on open and automatic close are enabled
- **WHEN** the program is launched with a password-protected archive and the user skips the password
- **THEN** the window SHALL stay open showing the unresolved result

#### Scenario: Manual drop still waits
- **GIVEN** automatic extraction on open is enabled
- **WHEN** the user drops a folder onto the open window
- **THEN** the folder SHALL be queued as waiting
- **AND** extraction SHALL NOT start automatically

#### Scenario: Already-open window does not auto-close
- **GIVEN** the window was opened manually and automatic extraction and auto-close are enabled
- **WHEN** another archive is opened from the operating system
- **THEN** the archive SHALL be queued and extracted automatically
- **AND** the window SHALL stay open after extraction finishes

## ADDED Requirements

### Requirement: Single-instance path forwarding
When another instance of the graphical program is already running for the same user data folder, starting `deepunzip-gui` again (other than `--self-check`) SHALL forward any opened paths (resolved to absolute paths) to the running instance, raise its window, and exit with code 0 without opening a second window.

#### Scenario: Opening a second archive forwards to the running window
- **GIVEN** a graphical window is already running for the user's data folder
- **WHEN** another process starts `deepunzip-gui --open /path/to/second.zip`
- **THEN** `/path/to/second.zip` SHALL be delivered to the running window
- **AND** the second process SHALL exit with code 0
