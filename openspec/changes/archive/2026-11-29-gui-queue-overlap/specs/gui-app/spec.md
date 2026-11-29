## MODIFIED Requirements

### Requirement: Queue of input roots
The window SHALL keep a queue with one entry per input root. An entry SHALL show its root and the paths that were added for it: the folder itself, or the files of that folder. The user SHALL be able to add folders and files by dropping them on the window, through a folder or file dialog, as program arguments, and on macOS by dropping them on the app icon. Adding SHALL NOT scan, rename, move or extract anything.

Paths SHALL share an entry only when their contents overlap, that is when a file or folder lies in a queued folder (it would otherwise be extracted twice), or when they are files of one folder. A file in the parent folder of a queued folder, or next to it, SHALL get an entry of its own. A path that a queued folder holds SHALL NOT be listed on its own, and the window SHALL say which queued folder it is extracted with. A path SHALL merge into an existing entry only while that entry is waiting; the entry SHALL keep the output folder that was chosen for it. A path that belongs to a root whose entry is running or finished SHALL become a new waiting entry. Every entry that is not running and not waiting for an answer SHALL be removable from the queue, and a Clear action SHALL remove all such entries at once. Removing an entry SHALL NOT change any file.

#### Scenario: Drop two folders
- **WHEN** the user drops `D:\a` and `E:\b` on the window
- **THEN** the queue SHALL show two waiting entries
- **AND** no file in either folder SHALL be changed

#### Scenario: Nested folder
- **GIVEN** `D:\a` is waiting in the queue
- **WHEN** the user adds `D:\a\sub`
- **THEN** the queue SHALL still show one entry for `D:\a`, listing `D:\a` only
- **AND** the window SHALL say that `D:\a\sub` is extracted with `D:\a`

#### Scenario: A file next to a queued folder
- **GIVEN** `D:\Downloads\BDNetdown` is waiting in the queue
- **WHEN** the user adds `D:\Downloads\x.zip`
- **THEN** the queue SHALL show two entries: `D:\Downloads\BDNetdown`, and `D:\Downloads` listing `x.zip`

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
