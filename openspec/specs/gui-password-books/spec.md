# gui-password-books Specification

## Purpose
TBD - created by archiving change add-gui-password-books. Update Purpose after archive.

## Requirements

### Requirement: Folder passwords on the selected root
For every entry selected in the queue, whether waiting, running or finished, the window SHALL offer a view of that root's folder book. It SHALL show the path of the folder book, each password in plain text with its current number in that root's list, and how many global passwords also apply. A root without a folder book SHALL show an empty list. For a root whose folder is the program folder, the view SHALL say that this folder's book is the global book and SHALL lead to the global passwords page.

#### Scenario: Folder with two passwords
- **GIVEN** the global book holds 12 passwords and `D:\mods\passwords.txt` holds 2
- **WHEN** the user selects `D:\mods` and opens its folder passwords
- **THEN** the two passwords SHALL be shown as text, numbered `#13` and `#14`
- **AND** the view SHALL say that 12 global passwords also apply

#### Scenario: Folder without a book
- **WHEN** the user opens the folder passwords of a root that has no `passwords.txt`
- **THEN** the list SHALL be empty and adding SHALL be possible

#### Scenario: The program folder as a root
- **WHEN** the user opens the folder passwords of an entry whose root is the program folder
- **THEN** the view SHALL say that its passwords are the global book

### Requirement: Edit the folder book
In the folder passwords view the user SHALL be able to add a password, remove one, and move one to the global book. Each edit SHALL be saved to the folder book at once, and the view SHALL then show the book as it is on disk, including lines added to the file by other means. An edit that cannot be saved SHALL show the error and SHALL be taken back, so that the list is as it was before the edit.

#### Scenario: Add the first password
- **GIVEN** `D:\mods` has no `passwords.txt`
- **WHEN** the user adds `mods-2024` in the folder passwords of `D:\mods`
- **THEN** `D:\mods\passwords.txt` SHALL hold `mods-2024`
- **AND** the list SHALL show it

#### Scenario: Move to global
- **WHEN** the user moves `mods-2024` to the global book
- **THEN** it SHALL disappear from the folder list and appear in the global list

#### Scenario: Read-only folder
- **WHEN** the user adds a password and the folder cannot be written
- **THEN** the error SHALL be shown
- **AND** the list SHALL NOT show the new password

### Requirement: Global passwords page
The window SHALL have a page for the global book. It SHALL show where the book is, each password in plain text with its number, and SHALL let the user add a password and remove one, saving each edit at once. Removing a global password SHALL ask for confirmation. The page SHALL say that the global book is tried on every folder, before the folder's own passwords, and where a folder's passwords are edited.

#### Scenario: Add a global password
- **WHEN** the user adds `shared-2024` on the global passwords page
- **THEN** the global `passwords.txt` SHALL hold it as its last password
- **AND** the page SHALL show it with the next number

#### Scenario: Remove with confirmation
- **WHEN** the user removes a global password and confirms
- **THEN** the global `passwords.txt` SHALL no longer hold it
- **AND** comments and the other passwords in the file SHALL be unchanged

### Requirement: Edits during a run take effect in that run
A password added in either editor while an entry is running SHALL be tried on every archive and set of that entry that is opened or retried after it was added, including a set whose password dialog is open at that moment. An archive that was already reported as unresolved for a password before the edit SHALL stay unresolved in that run. A password removed during a run SHALL NOT be tried on attempts that start after the removal, and SHALL NOT interrupt the attempt in progress.

#### Scenario: Add while a set is waiting for a password
- **GIVEN** a multipart set failed for a password and is deferred
- **WHEN** the user adds the right password to the folder book while the entry is still running
- **THEN** the set SHALL be retried with it before any password dialog for that set appears

#### Scenario: Add while the dialog for a set is open
- **GIVEN** the password dialog for a set is open
- **WHEN** the user adds the right password in the folder passwords tab and then skips the dialog
- **THEN** the set SHALL be tried once more and SHALL extract

#### Scenario: Add after an archive was given up
- **GIVEN** `locked.7z` was reported as unresolved for a password
- **WHEN** the user adds its password and the entry finishes
- **THEN** `locked.7z` SHALL still be unresolved in that result
- **AND** queueing the root again SHALL extract it

### Requirement: Numbers in a result and numbers in the editor
A result SHALL show the number a password had when its archive was opened. The editors SHALL show current numbers. When the list of a finished entry's root has changed since the entry finished, the folder passwords view SHALL say that the numbers in the result may no longer match.

#### Scenario: Global book grew after the run
- **GIVEN** an entry finished with an archive opened by `password #13`
- **WHEN** the user adds a global password and opens that entry's folder passwords
- **THEN** the view SHALL say that numbers in the result may no longer match the list
