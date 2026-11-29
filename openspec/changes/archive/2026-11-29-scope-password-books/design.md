## Context

`password_util.load_all_passwords(paths)` builds one `PasswordBook` per run. The book has two lists: `local_entries` from `passwords.txt` beside the program, and `dest_entries` from the `passwords.txt` of every path given on the command line. `get_passwords()` returns local entries followed by dest entries, without duplicates. Only `local_entries` can be changed and saved.

`main.extract_files` creates that book, one `SevenZipEngine` and one pool per root as local variables, and reuses the engine for every input root. `SevenZipEngine._candidates` reads the list on every attempt and `_ref` turns a password into `password #N` by reading the list again after the attempt. The pool bumps `_password_epoch` when a typed password works, so sets that failed on a password are retried.

`PasswordBook.save_passwords` rewrites the file in place: it keeps every line whose password is still in memory and drops every other password line. With more than one in-memory view of one file, a save by one view deletes what the other view added. That cannot happen today (one book per run, only the global file is written) and would happen as soon as folder books are written or a long-lived program keeps a book open.

"Beside the program" is computed inside `PasswordBook.__init__` (`sys.executable`'s folder when frozen, the repository root otherwise). Several tests redirect it by patching `PasswordBook.__file__`.

Two documents state the try order the wrong way round (folder first): `AGENTS.md` and `openspec/project.md`. The code tries global first.

No existing spec describes the password book, so this change adds the `password-books` capability and writes down today's behaviour together with the new scoping.

## Goals / Non-Goals

**Goals:**
- A folder book applies to its own input root only.
- Both books can be read and written through one small API that the command line and the graphical interface share, safely from two threads and without losing lines a person added by hand.
- A caller can hand its own book objects to the engine, so an editor and a running extraction work on the same data.

**Non-Goals:**
- Encrypting or hiding stored passwords. They stay plain text files the user owns.
- Reordering passwords inside a file from the tool.
- New command-line options.
- A per-archive password scope.
- A stable `password #N` across edits. The number is the position at the time an archive opened.

## Decisions

### D1. One program folder helper
A new module function returns the program folder: the executable's folder in a release package, the folder that contains the app bundle when the program is a macOS app bundle, and the repository root in a source run. `PasswordBook` uses it, and so will the user rules file and the settings file of later changes. Tests patch this one function; an autouse fixture points it at a temporary folder so no test reads or writes the developer's own files.

### D2. One object per file, one view per root
`BookFile` holds one `passwords.txt`: its path, its passwords in file order, a lock, and a change counter. A `PasswordBooks` store hands out exactly one `BookFile` per resolved path and builds a root's view from two of them: the global file and the root's folder file. When a root's folder file is the global file (the root is the program folder), the root has no separate folder book.

`extract_files` accepts a store from its caller and creates one when none is given. A learned global password is therefore seen by the next root without going through the disk.

Alternative considered: keep one `PasswordBook` and filter by root at lookup time. Rejected: numbering would depend on unrelated roots, and the lost-update problem above would remain.

### D3. A root's folder book is one file
The folder book of input root `R` is `R/passwords.txt` and nothing else. A file passed as input has its folder as the root, so it uses that folder's book.

This narrows today's reads in one case: when the user passes a folder and also a folder inside it, the inner folder's `passwords.txt` is no longer read, because the two paths merge into one root. One file read and one file written keeps "the folder book" a single thing that an editor can show and change.

### D4. Try order and numbering
Order within a root: the empty password, the global passwords in file order, then the folder passwords in file order, skipping a folder password that is also global. The candidate list and the reference of the password that worked are taken from the same snapshot, so a password removed during an attempt is still reported by its number.

`password #N` is the position in that snapshot. An add to the global book shifts the numbers of the folder passwords from then on.

### D5. Saving merges with the file
A save re-reads the file, removes only the lines of passwords that were removed through the API since the last load, appends passwords that were added, keeps every other line (comments, blank lines, passwords a person typed in meanwhile), and writes UTF-8 through a temporary file that replaces the original. After a save the in-memory list is the file's list.

A file that was decoded with a legacy code page is copied to `passwords.txt.bak` beside it before its first rewrite, and a notice says so. GBK is tried before Big5 today and accepts most Big5 bytes, so a Big5 file can be read wrongly; the backup keeps the original recoverable. Fixing the detection is not part of this change.

### D6. Writing a folder book
Add, remove and move-to-global work on the root's `BookFile`. A missing folder file is created on the first add. Removing the last password leaves the file in place. Move-to-global saves the global file first and the folder file second, so a failure between the two leaves the password in both books and never in neither.

### D7. Where a typed password goes
`SevenZipEngine` takes an optional callable that names the destination (`global` or `folder`) and asks it inside `remember`. Without the callable the destination is `global`, which is what the command line uses. The pool and the engine protocol used by the test doubles do not change.

### D8. A grown list is a learned password
The pool treats any growth of the root's list like a typed password that worked: it compares the store's change counter with the value it saw last, at the points where it decides what to retry and before it shows a prompt. Password-failed sets are tried again before the user is asked. A container that the user skipped at its prompt is tried once more from the book when the list grew while the prompt was open.

Each retry of a set costs probes from its fixed budget of 64, as a retry after a typed password does today.

## Risks / Trade-offs

- [Scripts that pass several folders and rely on one folder's `passwords.txt` opening another folder's archives stop working] → mark **BREAKING** in the release notes with the fix: put shared passwords in the global book.
- [A nested passed folder's book is no longer read (D3)] → named in the release notes next to the breaking change.
- [The folder a user points at is read-only] → a failed folder-book write is reported as a warning and does not stop the run, the same as a failed global save today.
- [Numbers shift when the global book grows during a run] → stated in the documentation; the graphical result view keeps what it showed.
- [Two program instances edit one file] → the merge save keeps both sets of additions; a removal by one instance can be undone by a later save of the other only if that instance re-added the password itself.

## Migration Plan

1. Land this change before any graphical-interface change.
2. Release notes state the breaking change, the nested-folder case and the one-line fix.
3. No data migration: both files keep their name, place and format.

## Open Questions

- Big5 detection: fix the decoding order with a test, or stop naming Big5 as supported. The READMEs name it today.
