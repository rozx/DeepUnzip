## 1. Tests first

- [x] 1.1 Program folder helper: executable's folder when frozen, the folder containing the bundle for a macOS app bundle, the repository root from source; never the working directory.
- [x] 1.2 `tests/conftest.py`: autouse fixture that points the helper at a temporary folder; move the tests that patch `PasswordBook.__file__` to it.
- [x] 1.3 A folder book's password is not tried on another input root in the same run (two roots, mocked engine); a global password is tried on every root.
- [x] 1.4 The folder book of a merged root is the root's file only; a passed file uses its folder's book; a root that is the program folder has no separate folder book and tries each password once.
- [x] 1.5 `password #N`: global first, then folder; a password in both books is tried once at its global position; two roots report the same number for their own first folder password; a typed global password shifts later folder numbers.
- [x] 1.6 Candidates and the reported reference come from one snapshot: a password removed during the attempt is still reported by number.
- [x] 1.7 Merge save: a line added to the file by hand after load survives an add and a remove; comments, blank lines and order are kept; the file is replaced in one step (a failing write leaves the old file).
- [x] 1.8 A GBK book is backed up to `passwords.txt.bak` before its first rewrite and rewritten as UTF-8; a UTF-8 book gets no backup. One test documents today's result for a Big5 file.
- [x] 1.9 Folder-book add creates the file; remove; move-to-global does not duplicate, and a failing folder save after the global save leaves the password in both books.
- [x] 1.10 A folder-book save into a read-only folder reports a warning and the run continues.
- [x] 1.11 A typed password goes to the global book by default and to the folder book when the destination callable says so; either way it is on disk before the next archive starts.
- [x] 1.12 One store, two roots: a password learned in root 1 is tried in root 2 even when the global save fails; one saved to root 1's folder book is not.
- [x] 1.13 The same path gives the same book object; edits from one thread while another reads do not corrupt the lists.
- [x] 1.14 Pool: a password added to the book by the caller during a run is used by containers opened later, and a password-failed set is retried before its prompt.
- [x] 1.15 Pool: a password added while a set prompt is open and then skipped gives the set one more attempt; a container skipped at its prompt is tried once more when the list grew.
- [x] 1.16 Existing password tests still pass with the new shapes (`tests/test_password_book.py`, `tests/test_password_reuse.py`, `tests/test_pool_engine.py`).

## 2. Implementation

- [x] 2.1 Program folder helper module; `PasswordBook` uses it.
- [x] 2.2 `BookFile` (path, entries, lock, change counter, merge save through a temporary file, legacy backup) and the `PasswordBooks` store (one object per resolved path, a view per root).
- [x] 2.3 Folder-scope `add` / `remove` / `move_to_global` on a root view.
- [x] 2.4 `password_util` and `main.extract_files`: optional store parameter, one view per input root, folder book from the root's folder only.
- [x] 2.5 `SevenZipEngine`: candidates and reference from one snapshot; optional destination callable used by `remember`.
- [x] 2.6 `WorkPool`: compare the book's change counter at the retry points, before each set prompt, and after a skipped prompt.
- [x] 2.7 Notices for a failed folder-book save and for the legacy backup, in all five languages.
- [x] 2.8 `const.py`: add `passwords.txt.bak` to the ignored input files, with a test that it is not scanned.

## 3. Documentation

- [x] 3.1 `AGENTS.md`: the two scopes and their write rules instead of "target-directory books are read-only sources"; correct the try order (global first); the program folder definition.
- [x] 3.2 `CLAUDE.md` and `openspec/project.md`: one view per input root; correct the discovery order.
- [x] 3.3 Passwords section of the five READMEs: the two scopes, the isolation between folders, the single folder file per root.
- [ ] 3.4 Release notes: both **BREAKING** notes with the fix (put shared passwords in the global book).

## 4. Validation

- [x] 4.1 `poetry run pytest -q`, `flake8`, `mypy`, `black`, `deepunzip --help`.
- [x] 4.2 Real engine: two folders, each with an archive locked by a password that is only in its own folder book; both extract, and neither password is reported for the other folder.
- [x] 4.3 `openspec validate scope-password-books --strict`.
