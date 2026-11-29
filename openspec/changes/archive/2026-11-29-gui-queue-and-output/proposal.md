## Why

Trying the graphical program, the owner found two gaps. An entry that has run stays in the queue until the program closes: only a waiting entry can be removed, and there is no way to clear the queue. And the output folder can only be chosen per entry, before Start; there is no default, so a user who wants everything extracted into one place has to choose a folder for every entry.

## What Changes

- Every entry that is not running can be removed from the queue, finished ones included, and a Clear button removes all of them at once. Removing an entry touches no file.
- The Settings page gets a third choice: where extracted files go by default. Either inside each input folder (`<root>/unzipped`, the default, as today), or in one folder the user picks, in which each input folder gets a folder of its own named after it (`<folder>/<root name>`; a second waiting entry with the same name gets `<root name> (2)`, and so on). Two roots cannot share one output folder (the engine refuses it), which is why each gets its own.
- A folder chosen for one entry still wins over the default. The default applies to entries that start after it was chosen; a running entry keeps its folder.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `gui-app`: "Queue of input roots" (removal and Clear), "Choose the output folder before a root starts" (the default from the Settings page).
- `gui-settings`: "Settings page with the engine's existing choices" (the default output folder).

## Impact

- Code: `gui/queue_model.py` (removal of any entry not running, the default output of waiting entries, the check of all outputs together), `gui/view_model.py` (`QueueEntry.default_output`), `gui/controller.py` (`clear`, the default output read from the settings), `gui/settings_store.py` and `gui/settings.py` (the choice and its folder), the views (the × and the Clear button, the remove button of a finished entry, the new Settings card), five-language texts.
- No engine change: an entry's output reaches `extract_files(output_dirs=...)` as a chosen folder does today.
- Dependency order: after `add-gui-app` and `add-gui-settings`; ships in 3.0.0.
