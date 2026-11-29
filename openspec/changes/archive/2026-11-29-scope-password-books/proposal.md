## Why

Passwords have two natural scopes: the ones a user reuses everywhere, and the ones that belong to one download folder. Today the tool reads both kinds but treats them as one flat list: when a run is given several folders, every folder's `passwords.txt` is merged into one book and tried on every folder, and only the book beside the program can be written. The planned graphical interface lets the user view and edit both books while an extraction runs, so the scopes must be real in the engine first, and the books must be safe to share between an editor and a running extraction.

## What Changes

- Two password scopes with defined behaviour: the **global book** (`passwords.txt` in the program folder) is used for every input root, and a **folder book** (`passwords.txt` in an input root's folder) is used for that root only.
- **BREAKING**: with several input roots in one run, a folder book no longer applies to the other roots. Each root is tried with the global book followed by its own folder book.
- **BREAKING**: a root's folder book is the one file in the root's folder. When a folder and a folder inside it are passed together, the inner folder's `passwords.txt` is no longer read.
- `password #N` (and `password_index` in JSON output) is the position in the root's own list when the archive opened: global passwords first, then that root's folder passwords.
- A folder book can be written: add a password, remove one, and move one to the global book.
- Saving a book no longer drops lines the tool did not remove: it merges with the file on disk, replaces the file in one step, and keeps a backup before rewriting a file in a legacy code page.
- A password typed at a prompt is saved to the book the caller chooses. The command line keeps today's behaviour and saves to the global book.
- A caller can hand the engine the book objects to use. A password that enters a running root's list by any means is tried from then on, and password-failed sets are retried before the user is asked.
- The "program folder" is defined once, including the macOS app-bundle case, and is resolved by one helper that later changes reuse.
- No new command-line option.

Dependency order: this change is first. `externalize-cloak-rules`, `add-gui-app`, `add-gui-password-books`, `add-gui-settings` and `package-gui-release` depend on it.

## Capabilities

### New Capabilities
- `password-books`: where passwords are read from, which input root each book applies to, the order they are tried in, how a password is referred to in output, how books are saved, and how they are shared with a caller.

### Modified Capabilities
- `work-pool-extraction`: "Defer failed sets until quiescence" (a set that failed for a password is retried when the root's password list grew, which the code already does for typed passwords and the requirement did not say), "Prompt for a multipart password at most once per set" and "Save a typed password as soon as it works" (they name the root's password list and the chosen book).
- `terminal-output`: "Never print passwords" refers to the input root's password list.
- `machine-readable-output`: "Never include passwords in JSON" refers to the input root's password list.
- `cross-platform-runtime`: new requirement that defines the program folder for user files.

## Impact

- Code: `deepunzip/classes/PasswordBook.py` (one object per file, root views, merge save, lock, change counter), new program-folder helper, `deepunzip/modules/password_util.py`, `deepunzip/modules/pool_engine.py` (snapshot for candidates and reference, destination callable), `deepunzip/modules/work_pool.py` (retry when the list grew, also around prompts), `deepunzip/main.py` (`extract_files` takes a book store and uses one view per root).
- Documentation: `AGENTS.md` (folder books stop being read-only sources; the try order is stated the wrong way round today), `CLAUDE.md`, `openspec/project.md` (same order fix), the Passwords section of the five READMEs, and the release notes (two breaking changes).
- Tests: `tests/test_password_book.py` (pins the shape of `load_all_passwords` and patches the program folder through `PasswordBook.__file__`), `tests/test_password_reuse.py`, `tests/test_pool_engine.py`, `tests/test_work_pool.py`, `tests/conftest.py` (program-folder fixture), and new tests for folder-book writes and merge saves.
- Output: no new events. The meaning of `password_index` changes only for runs with several input roots that have folder books.
