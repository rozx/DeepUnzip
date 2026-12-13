# gui-app Specification

## Purpose
TBD - created by archiving change add-gui-app. Update Purpose after archive.

## Requirements

### Requirement: Optional graphical program
The project SHALL provide a graphical program started with the `deepunzip-gui` command. Its graphical toolkit SHALL be an optional dependency. The console program SHALL NOT import the graphical package and SHALL behave the same whether or not the toolkit is installed. Started without the toolkit installed, `deepunzip-gui` SHALL print one line that says what to install and SHALL exit with code 2.

The graphical program SHALL extract through the same engine as the console program and SHALL NOT make any network request.

#### Scenario: Toolkit not installed
- **WHEN** a developer runs `deepunzip-gui` in an environment without the optional graphical dependency
- **THEN** one line SHALL name the missing dependency
- **AND** the exit code SHALL be 2

#### Scenario: Console program unaffected
- **WHEN** `deepunzip --help` runs in an environment without the optional graphical dependency
- **THEN** it SHALL succeed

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

### Requirement: Single-instance path forwarding
When another instance of the graphical program is already running for the same user data folder, starting `deepunzip-gui` again (other than `--self-check`) SHALL forward any opened paths (resolved to absolute paths) to the running instance, raise its window, and exit with code 0 without opening a second window.

#### Scenario: Opening a second archive forwards to the running window
- **GIVEN** a graphical window is already running for the user's data folder
- **WHEN** another process starts `deepunzip-gui --open /path/to/second.zip`
- **THEN** `/path/to/second.zip` SHALL be delivered to the running window
- **AND** the second process SHALL exit with code 0

### Requirement: Check every entry before it runs
When the user starts, and before any file is changed, the window SHALL check each entry of the batch. An entry SHALL fail, with the reason shown, and SHALL NOT be run, when one of its paths no longer exists, or when another running process is working in its root. The 7-Zip engine SHALL be checked before each entry runs; when it cannot be found the entry SHALL fail with that reason and no file of it SHALL be renamed. An unexpected error while an entry runs SHALL end that entry as failed with the error text, and the next entry SHALL still run.

#### Scenario: Folder deleted while waiting
- **GIVEN** `D:\a\sub` is waiting and was deleted on disk
- **WHEN** the user starts
- **THEN** the entry SHALL be shown as failed because the folder is missing
- **AND** no file in `D:\a` SHALL be changed

#### Scenario: Engine missing
- **WHEN** an entry is about to run and the 7-Zip engine cannot be found
- **THEN** the entry SHALL be shown as failed with that reason
- **AND** no file in its root SHALL be renamed

#### Scenario: Another instance
- **GIVEN** another running process has a work directory in `D:\a`
- **WHEN** the user starts an entry for `D:\a`
- **THEN** the entry SHALL be shown as failed because the folder is in use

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

### Requirement: Show progress from engine events
While an entry runs the window SHALL show, from the engine's events: the round number, how many archives are finished and how many are pending, the archive or set in progress with its percentage and, when known, bytes done and total, and one line per finished item with its file count and password reference. An item that the engine reports as unresolved SHALL be marked with its reason at once; the mark SHALL be removed when the engine later works on that item again, and the final result SHALL replace the live list. The queue entry SHALL show the entry's state.

#### Scenario: A set being assembled
- **WHEN** the engine reports 41% for `TexturePack.part1.rar`
- **THEN** the window SHALL show that set as in progress at 41%

#### Scenario: Wrong passwords during the run
- **WHEN** the engine reports `locked.7z` as unresolved for a password
- **THEN** the item list SHALL mark `locked.7z` with that reason while the entry is still running

#### Scenario: A deferred set gets its missing volume
- **GIVEN** a set was marked unresolved for a missing volume
- **WHEN** the volume turns up later and the set extracts
- **THEN** the mark SHALL be gone and the set SHALL be shown as finished

### Requirement: Show the engine's messages
The window SHALL keep every warning and information message the engine reports, with its level, and SHALL show them with the entry that was running or starting when the message arrived.

#### Scenario: A source could not be removed
- **WHEN** the engine warns that `a.7z` could not be moved to the recycle bin
- **THEN** the entry's messages SHALL contain that warning

#### Scenario: Volumes restored without a question
- **GIVEN** an interrupted run left moved volumes and no pending renames in `D:\mods`
- **WHEN** `D:\mods` starts
- **THEN** the entry's messages SHALL say how many volumes were restored
- **AND** no dialog SHALL be shown for it

### Requirement: Pause, resume and cancel
While a batch runs the window SHALL offer Pause and Cancel, and Resume while the batch is pausing or paused, acting through the engine's run control. After a pause request it SHALL say that the run stops after the current archive, and then that it is paused; a pause that is reached between two entries SHALL be shown as paused with Resume available. After a cancel it SHALL show the running entry as cancelled with its result, and entries that did not start SHALL stay waiting. A cancel or a pause SHALL apply to the current batch only, and SHALL NOT affect a batch that is started later.

Closing the window while a batch runs SHALL ask for confirmation. When confirmed, the window SHALL answer any open dialog with its default, cancel the run, and exit after the running entry has finished in order.

#### Scenario: Pause requested mid-archive
- **WHEN** the user presses Pause while an archive is extracting
- **THEN** the window SHALL say the run is pausing after the current archive
- **AND** Cancel SHALL stay available

#### Scenario: Pause reached between two entries
- **GIVEN** a pause was requested during the last archive of the first of two entries
- **WHEN** the first entry has finished
- **THEN** the window SHALL say the run is paused, with Resume available
- **AND** the second entry SHALL still be waiting

#### Scenario: Cancel with a waiting entry
- **GIVEN** `D:\a` is running and `E:\b` is waiting
- **WHEN** the user presses Cancel
- **THEN** `D:\a` SHALL be shown as cancelled
- **AND** `E:\b` SHALL still be waiting

#### Scenario: Start again after a cancel
- **GIVEN** a batch was cancelled
- **WHEN** the user starts the waiting entries
- **THEN** they SHALL run normally

#### Scenario: Close during a run
- **WHEN** the user closes the window during a run and confirms
- **THEN** after the program has exited, no work directory SHALL remain in the running root, unless an engine rule required keeping it

### Requirement: Password dialog
When the engine asks for a password the window SHALL show a dialog that names the input root and the archive and offers the three console answers: use a typed password, skip this archive, skip every further password question. The typed password SHALL be shown as typed. The dialog SHALL let the user choose where a working password is saved: the global book, which is the default, or the root's folder book. Closing the dialog SHALL count as skipping the archive. Skipping every further question SHALL hold until the batch ends, across its entries. The rest of the window, including Cancel and the window's close button, SHALL stay usable while the dialog is open.

#### Scenario: Save to the folder book
- **WHEN** the user types a password, chooses the folder book and the password opens the archive
- **THEN** the password SHALL be saved to that root's folder book

#### Scenario: Skip all across entries
- **GIVEN** a batch of two entries
- **WHEN** the user chooses to skip every further password question in the first entry
- **THEN** no password dialog SHALL appear for the second entry in that batch

#### Scenario: Cancel while the dialog is open
- **WHEN** the user presses Cancel while a password dialog is open
- **THEN** the dialog SHALL close and the entry SHALL be finished as cancelled

### Requirement: Interrupted-run dialog
When an entry that is starting has pending renames of an interrupted run, the window SHALL show a dialog that says how many moved volumes were restored automatically, lists the renames (the first ten and a count of the rest), says when they were recorded for another folder, and asks whether to revert them. The default answer, and the answer when the dialog is closed, SHALL be to keep the current names and continue.

#### Scenario: Pending renames
- **GIVEN** `D:\mods` holds a rename history with three entries from an interrupted run
- **WHEN** `D:\mods` starts
- **THEN** a dialog SHALL list the three renames and ask whether to revert them
- **AND** extraction SHALL continue after either answer

### Requirement: Result view
When an entry has finished the window SHALL show:

- whether everything was resolved, something is unresolved, the entry was cancelled, or it failed;
- every unresolved item with its reason and where it is now, under the name it has on disk after the run (still in the input folder, or in the output folder); for an inner archive that a cancel left unfinished, that it was not kept and which kept source produces it again;
- the lineage of extracted sets and archives, including the original name of an uncloaked file;
- how many files were written and where, and how many source files were recycled, deleted or kept.

It SHALL let the user open the output folder and queue the root again. Passwords from a book SHALL be referred to as `password #N`, and a typed password as typed.

#### Scenario: One archive needs a password
- **GIVEN** a finished entry in which `locked.7z` could not be opened
- **THEN** the result SHALL list `locked.7z` with reason password and say it is still in the input folder
- **AND** the user SHALL be able to queue the root again

#### Scenario: Cancelled with an unfinished inner archive
- **GIVEN** an entry was cancelled while `inner.7z` from `outer.7z` was unfinished
- **THEN** the result SHALL say that `inner.7z` was not kept and that `outer.7z` is still in the input folder
- **AND** it SHALL NOT show a location in the output folder for `inner.7z`

#### Scenario: Kept source that had been uncloaked
- **GIVEN** `movie.7z.001删除` was renamed during the run and its set was not extracted
- **WHEN** the entry has finished
- **THEN** the result SHALL list it as `movie.7z.001删除`

#### Scenario: Open the output folder
- **WHEN** the user asks to open the output folder of a finished entry
- **THEN** the system file manager SHALL open that folder

### Requirement: Language, theme and links
Every text of the window SHALL come from the message catalog in the five supported languages, and the window SHALL use one language per start, chosen by the same rule as the console program. On macOS the system language SHALL be found also when the program was started by double click. The window SHALL use a dark theme. It SHALL offer a link to the project page and a link to the issue form, opened in the system browser.

#### Scenario: Japanese system
- **WHEN** the graphical program starts on a system whose language is Japanese
- **THEN** every label SHALL be Japanese

#### Scenario: macOS app started by double click
- **GIVEN** a macOS system set to Korean, and no language environment variable
- **WHEN** the app is started from the file manager
- **THEN** every label SHALL be Korean

#### Scenario: Report a problem
- **WHEN** the user follows the issue link
- **THEN** the system browser SHALL open the project's new-issue page

### Requirement: Overview of a waiting entry
For a waiting entry the window SHALL show what its folder holds and what will happen when it runs. What the folder holds SHALL be read the way the run would scan it, away from the interface thread and without changing any file: how many archives there are (a multipart set counting once), how many of them are multipart sets, their total size, how many file names look disguised, how many other files there are, and the largest archives with their size. What will happen SHALL say how many passwords will be tried, the global ones and the folder's own, or that a locked archive will ask for a password when there is none, and whether extracted originals go to the recycle bin or are deleted permanently. Until the folder has been read the overview SHALL say that it is looking.

#### Scenario: A folder with archives
- **GIVEN** `D:\Downloads` holds `photos.7z`, `movie.part1.rar`, `movie.part2.rar` and `readme.txt`
- **WHEN** `D:\Downloads` is waiting in the queue
- **THEN** its overview SHALL show 2 archives, 1 multipart set and 1 other file
- **AND** no file in `D:\Downloads` SHALL be changed

#### Scenario: Passwords
- **GIVEN** the global book holds 2 passwords and `D:\Downloads\passwords.txt` holds 1 more
- **WHEN** `D:\Downloads` is waiting
- **THEN** its overview SHALL say that 3 passwords will be tried, 2 global and 1 of this folder
