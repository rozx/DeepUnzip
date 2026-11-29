## Context

After `scope-password-books`, a `PasswordBooks` store holds one object per `passwords.txt`, safe to read and change from two threads, and gives each input root a view: the global file plus the file in the root's folder. A save merges with the file on disk. The engine accepts the store from its caller, takes its candidates from a snapshot per attempt, and retries password-failed sets when a root's list has grown, also around an open prompt. A root whose folder is the program folder has no folder book of its own.

After `add-gui-app`, the window has a navigation rail, a queue with one entry per root, and a detail pane with tabs for the selected entry. Its worker passes the window's store to every engine call, so the editor and a running extraction already work on the same objects. Dialogs do not block the window.

## Goals / Non-Goals

**Goals:**
- Select a folder, see and edit its passwords without leaving the queue.
- One place for the passwords shared by all folders.
- An edit made during a run is useful in that run.

**Non-Goals:**
- Masking passwords, a master password, or the operating system's keychain.
- Reordering passwords. File order is kept, new ones are appended.
- Editing comments or blank lines of the files.
- Importing from other tools.
- Any engine change. Everything the editors need is delivered by `scope-password-books`.

## Decisions

### D1. Folder book lives on the root, global book on its own page
The folder tab exists for every selected entry, with a badge showing the count, so the passwords are one click from the folder they belong to. The tab also says how many global passwords apply and links to the global page. For a root that is the program folder the tab says that this folder's `passwords.txt` is the global book and links to the global page instead of showing a second editor.

### D2. Plain text
Both editors and their input fields show passwords as text. The files are plain text beside the user's own data, and hiding them in the interface would only make editing error-prone. Results keep the `password #N` reference so screenshots of a result do not leak a password.

### D3. Numbers are the current position
Each row shows the number the password has now in the selected root's list: global rows from 1, folder rows after the global count, skipping a password that is also global. A result shows the number a password had when its archive opened. The two can differ after the global book has grown or shrunk; the tab says so when the list changed since the entry finished.

### D4. Edits go through the shared store
The controller calls the store's add, remove and move on the interface thread. Because the running engine holds the same objects, a new password is tried on archives and sets that are opened or retried afterwards, and a removed one is not tried on later attempts; neither interrupts the attempt in progress. An archive that was already given up for a password in this run stays unresolved; "queue again" retries it.

### D5. Save on every edit
There is no Save button: each add, remove or move writes the file at once, like the console saves a learned password at once. The view shows the list as the store reports it after the save, so a line someone added to the file by hand appears, and a failed save shows the error with the list unchanged: the editor takes back its own edit and does not reload the book from the file, because a reload would also drop a password the engine learned and could not save yet, which must stay in memory for the rest of the run.

## Risks / Trade-offs

- [A password visible on screen during a screen share] → accepted by the owner; results still show only numbers.
- [Removing a password another root relies on] → global removals ask for confirmation.
- [Each retry of a password-failed set uses part of its fixed probe budget] → adding passwords one by one to a very large set can exhaust it; the result then says "too many combinations" and "queue again" starts fresh.

## Migration Plan

Additive.

## Open Questions

- Should the graphical result view show the password itself instead of `password #N`? The owner asked for no masking in the editors; results were left as numbers.
