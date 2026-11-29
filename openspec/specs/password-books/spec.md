# password-books Specification

## Purpose
TBD - created by archiving change scope-password-books. Update Purpose after archive.

## Requirements

### Requirement: Global and folder password books
The system SHALL read passwords from two kinds of book, both named `passwords.txt`:

- the **global book**, in the program folder (see `cross-platform-runtime`);
- the **folder book** of an input root, in that root's folder.

A file passed as input has its folder as the input root and so uses that folder's book. An input root whose folder is the program folder SHALL have no folder book separate from the global book.

Each line of a book holds one password. Blank lines and lines that start with `#` SHALL be ignored, and a password that starts with `#` SHALL be written with a leading backslash. The system SHALL read a book encoded as UTF-8 (with or without a byte order mark), GBK or UTF-16.

#### Scenario: Both books present
- **GIVEN** the global book holds `alpha` and the input root `D:\mods` holds a `passwords.txt` with `beta`
- **WHEN** `D:\mods` is extracted
- **THEN** both `alpha` and `beta` SHALL be tried on its archives

#### Scenario: A file as input
- **WHEN** the user passes `D:\mods\pack.7z.001`
- **THEN** the folder book SHALL be `D:\mods\passwords.txt`

#### Scenario: Nested folders passed together
- **GIVEN** `D:\a\sub\passwords.txt` holds `inner`
- **WHEN** the user passes `D:\a` and `D:\a\sub` in one run
- **THEN** the folder book of the merged root SHALL be `D:\a\passwords.txt` only
- **AND** `inner` SHALL NOT be tried

#### Scenario: The input root is the program folder
- **WHEN** the user passes the program folder as input
- **THEN** each password in its `passwords.txt` SHALL be tried once, as a global password

### Requirement: A folder book applies to its own input root only
The system SHALL try a folder book's passwords only on archives of the input root that book belongs to. The global book SHALL be tried on every input root.

#### Scenario: Two input roots with their own books
- **GIVEN** `D:\a\passwords.txt` holds `only-a` and `E:\b\passwords.txt` holds `only-b`
- **WHEN** the user passes `D:\a` and `E:\b` in one run
- **THEN** `only-a` SHALL NOT be tried on archives of `E:\b`
- **AND** `only-b` SHALL NOT be tried on archives of `D:\a`

#### Scenario: Global password on every root
- **GIVEN** the global book holds `shared`
- **WHEN** the user passes `D:\a` and `E:\b` in one run
- **THEN** `shared` SHALL be tried on archives of both roots

### Requirement: Password order and numbering per input root
For each input root the system SHALL try, in this order: the empty password, the global book's passwords in file order, then the folder book's passwords in file order. A folder password that is also in the global book SHALL be tried once, at its global position.

Output SHALL refer to a book password by its position in that root's list at the time the archive or set was opened, counting from 1 and not counting the empty password (`password #N`, and `password_index` in JSON output). A password that was in the list when an attempt started SHALL be reported by its number even if it is removed during the attempt.

#### Scenario: Numbering continues into the folder book
- **GIVEN** the global book holds 12 passwords and the folder book of `D:\mods` holds 2 more
- **WHEN** an archive in `D:\mods` opens with the folder book's second password
- **THEN** the output SHALL name it `password #14`

#### Scenario: Same number, different roots
- **GIVEN** the global book holds 12 passwords, and `D:\a` and `E:\b` each have a folder book with one password
- **WHEN** an archive in each root opens with its folder password
- **THEN** both SHALL be reported as `password #13`

#### Scenario: Numbers shift after a global password is learned
- **GIVEN** the global book holds 12 passwords and the folder book holds `folder-pw`
- **WHEN** a typed password is saved to the global book and a later archive opens with `folder-pw`
- **THEN** that archive SHALL be reported as `password #14`

### Requirement: Saving a book keeps what the tool did not change
The system SHALL be able to add a password to a book and remove one from it. A save SHALL re-read the file and SHALL change only what was changed through the tool: it SHALL remove the lines of removed passwords, append added passwords, and keep every other line, including comments, blank lines, and passwords added to the file by other means since it was loaded. It SHALL write UTF-8 and SHALL replace the file in one step, so an interrupted save leaves the old file. A failed save SHALL be reported as a warning and SHALL NOT stop the run.

Before the first rewrite of a book that was read in a legacy code page, the system SHALL keep a copy named `passwords.txt.bak` beside it and SHALL say so. The system SHALL NOT scan `passwords.txt.bak` as input.

#### Scenario: Remove a global password
- **GIVEN** the global book holds `alpha`, a comment line, and `beta`
- **WHEN** `alpha` is removed and the book is saved
- **THEN** the file SHALL hold the comment line and `beta`, in that order

#### Scenario: A line added by hand survives
- **GIVEN** the tool loaded a book that holds `alpha`
- **AND** the user then adds `by-hand` to the file with an editor
- **WHEN** the tool adds `beta` and saves
- **THEN** the file SHALL hold `alpha`, `by-hand` and `beta`

#### Scenario: Legacy code page
- **GIVEN** a folder book encoded as GBK
- **WHEN** a password is added to it
- **THEN** `passwords.txt.bak` SHALL hold the original bytes
- **AND** `passwords.txt` SHALL be UTF-8

### Requirement: Write a folder book
The system SHALL be able to add a password to an input root's folder book, remove one from it, and move one from it to the global book, with the saving rules above. Adding the first password to a root that has no folder book SHALL create the file. Moving a password to the global book SHALL append it to the global book, unless the global book already holds it, and then remove it from the folder book; a failure SHALL NOT leave the password in neither book.

#### Scenario: First folder password
- **GIVEN** `D:\mods` has no `passwords.txt`
- **WHEN** `mods-2024` is added to the folder book of `D:\mods`
- **THEN** `D:\mods\passwords.txt` SHALL exist and hold `mods-2024`

#### Scenario: Move to global
- **GIVEN** the folder book of `D:\mods` holds `mods-2024` and the global book does not
- **WHEN** `mods-2024` is moved to the global book
- **THEN** the global book SHALL hold `mods-2024`
- **AND** the folder book of `D:\mods` SHALL NOT hold it

#### Scenario: Read-only folder
- **WHEN** a password is added to the folder book of a folder that cannot be written
- **THEN** a warning SHALL be reported
- **AND** the run SHALL continue

### Requirement: Choose where a typed password is saved
A password the user types at a prompt SHALL be saved to the global book by default. A caller SHALL be able to choose the input root's folder book instead. A password saved to a folder book SHALL NOT be tried on other input roots.

The command-line prompt SHALL save to the global book.

#### Scenario: Default destination
- **WHEN** the user types a password that opens an archive, and no destination was chosen
- **THEN** the password SHALL be appended to the global book

#### Scenario: Folder destination
- **GIVEN** a run with input roots `D:\a` and `E:\b`
- **WHEN** a password typed for an archive in `D:\a` is saved to the folder book of `D:\a`
- **THEN** `D:\a\passwords.txt` SHALL hold it
- **AND** it SHALL NOT be tried on archives of `E:\b`

### Requirement: Books shared with a caller
A caller SHALL be able to give the engine the book objects to use, and the engine SHALL create its own when none are given. The same file SHALL be represented by one object, so that a change made by the caller is seen by a running extraction and the other way round. Reading and changing a book SHALL be safe from two threads.

A password that enters an input root's list while that root is running, by any means, SHALL be tried on every archive and set that is opened or retried afterwards.

#### Scenario: Learned in one root, used in the next
- **GIVEN** two input roots and a global book that cannot be saved
- **WHEN** a typed password opens an archive in the first root
- **THEN** it SHALL still be tried in the second root

#### Scenario: Added by the caller during a run
- **GIVEN** a caller holds the books of a running root
- **WHEN** the caller adds a password to the folder book
- **THEN** a container opened afterwards SHALL be tried with it
