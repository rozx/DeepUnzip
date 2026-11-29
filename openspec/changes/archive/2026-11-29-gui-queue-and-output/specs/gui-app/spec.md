## MODIFIED Requirements

### Requirement: Queue of input roots
The window SHALL keep a queue with one entry per input root. An entry SHALL show its root and the paths that were added for it: the folder itself, or the files of that folder. The user SHALL be able to add folders and files by dropping them on the window, through a folder or file dialog, as program arguments, and on macOS by dropping them on the app icon. Adding SHALL NOT scan, rename, move or extract anything.

A path SHALL merge into an existing entry of the same root only while that entry is waiting; the entry SHALL keep the output folder that was chosen for it. A path that belongs to a root whose entry is running or finished SHALL become a new waiting entry. Every entry that is not running and not waiting for an answer SHALL be removable from the queue, and a Clear action SHALL remove all such entries at once. Removing an entry SHALL NOT change any file.

#### Scenario: Drop two folders
- **WHEN** the user drops `D:\a` and `E:\b` on the window
- **THEN** the queue SHALL show two waiting entries
- **AND** no file in either folder SHALL be changed

#### Scenario: Nested folder
- **GIVEN** `D:\a` is waiting in the queue
- **WHEN** the user adds `D:\a\sub`
- **THEN** the queue SHALL still show one entry for `D:\a`

#### Scenario: Two files of one folder
- **WHEN** the user adds `D:\mods\a.7z` and `D:\mods\b.7z`
- **THEN** the queue SHALL show one entry for `D:\mods` that lists both files

#### Scenario: Path added for a root that is running
- **GIVEN** the entry for `D:\a` is running
- **WHEN** the user adds `D:\a\late.7z`
- **THEN** a new waiting entry for `D:\a` SHALL be shown
- **AND** the running entry SHALL NOT change

#### Scenario: Program arguments
- **WHEN** the program is started with a folder path as an argument
- **THEN** that folder SHALL be in the queue as a waiting entry
- **AND** extraction SHALL NOT start

#### Scenario: Remove a finished entry
- **GIVEN** the entry for `D:\a` has finished
- **WHEN** the user removes it
- **THEN** the queue SHALL no longer show it
- **AND** no file SHALL be changed

#### Scenario: Clear while a root runs
- **GIVEN** `D:\a` has finished, `E:\b` is running and `F:\c` is waiting
- **WHEN** the user clears the queue
- **THEN** the queue SHALL show only `E:\b`

### Requirement: Choose the output folder before a root starts
For a waiting entry the window SHALL show the output folder that will be used and SHALL let the user choose another one. Without a chosen folder an entry SHALL use the default of the settings page: `<root>\unzipped`, or, when a default folder was chosen there, a folder named after the root in that folder, with ` (2)`, ` (3)` and so on added to a name that another waiting entry already uses. Every output folder, chosen or default, SHALL be checked with the engine's rules for output folders against every other entry in the queue and its output folder, and a folder that is not allowed SHALL be refused with the reason before the entry starts. A changed default SHALL apply to waiting entries; a running or finished entry SHALL keep its folder.

#### Scenario: Default
- **WHEN** a root `D:\mods` is waiting, no folder was chosen and the settings page has no default folder
- **THEN** the window SHALL show `D:\mods\unzipped` as its output folder

#### Scenario: Default folder of the settings page
- **GIVEN** the default folder is `E:\out`
- **WHEN** `D:\mods` and `F:\new\mods` are waiting and no folder was chosen for either
- **THEN** their output folders SHALL be `E:\out\mods` and `E:\out\mods (2)`

#### Scenario: A chosen folder wins
- **GIVEN** the default folder is `E:\out`
- **WHEN** the user chooses `G:\mine` for `D:\mods`
- **THEN** its output folder SHALL be `G:\mine`

#### Scenario: Folder not allowed
- **WHEN** the user chooses the input root itself as the output folder
- **THEN** the choice SHALL be refused with the reason

#### Scenario: Output folder is another queued root
- **GIVEN** `D:\a` and `E:\b` are waiting
- **WHEN** the user chooses `E:\b` as the output folder of `D:\a`
- **THEN** the choice SHALL be refused with the reason
