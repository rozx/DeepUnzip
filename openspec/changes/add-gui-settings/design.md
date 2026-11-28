## Context

The engine has two user choices outside the per-folder ones: whether consumed sources go to the recycle bin (`use_recycle_bin`, console flag `--permanent-delete`) and the output language (`DEEPUNZIP_LANG`, else the system UI language, else English). `i18n.get_language` resolves the language on first use and `i18n.set_language` can set it at any time; importing `deepunzip.main` uses it early, because the command-line help texts are built at import. Nothing is stored between runs except `passwords.txt`, and after `externalize-cloak-rules` the user rules file, both in the program folder.

## Goals / Non-Goals

**Goals:**
- The two existing choices, remembered.
- A wrong or damaged settings file never stops the program.

**Non-Goals:**
- New engine options (limits, thread counts, retries).
- A default output folder for all roots. The output folder is chosen per root (`add-output-location`, `add-gui-app`).
- Theme selection.
- Settings for the console program.

## Decisions

### D1. Stored in the program folder
`deepunzip-gui-settings.json` in the program folder, resolved by the helper from `scope-password-books`. It keeps every user-owned file of a portable copy in one folder, next to `passwords.txt` and `cloaked_file_rules.json`. The file name is added to the ignored input files, so it is never scanned when the program folder is an input root.

Format: `{"version": 1, "language": "system" | "en" | "zh" | "zh-TW" | "ja" | "ko", "permanent_delete": false}`. Unknown keys are kept on save. A missing file, invalid JSON, or an unknown value for a key means the default for that key. A failed save shows an error; the choice still applies until the program closes.

### D2. Language precedence and timing
`DEEPUNZIP_LANG` stays first: it is an explicit per-launch override and scripts rely on it. The saved choice is second, and only the graphical program passes one. At start the graphical program reads its settings and calls `i18n.set_language(resolve_language(saved choice))` before it builds its first view; import order does not matter, because no module of the graphical package asks for a text at import time.

A change made on the page applies at the next start, and the page shows that note in both the current and the newly chosen language. The catalog could switch at once, but every view that is already built would keep its old texts.

Alternative considered: retranslate the open window at once. Rejected for now: every view would need to rebuild its texts, for a setting changed once.

### D3. Deletion mode applies to the next root
The controller reads the choice when a root starts. A running root keeps the mode it started with, so a change mid-run cannot make half of a root's sources unrecoverable.

Choosing permanent deletion asks for confirmation once, naming the consequence.

### D4. About
Version from `deepunzip.__version__`. The 7-Zip version comes from `7z/manifest.json`. The release archive ships that file beside the program, but the program's own bundle does not contain it, so the graphical build adds it as bundled data (`package-gui-release`); a source run reads it from the repository. When it cannot be read the page shows the program version alone. The page also shows the program folder, where `passwords.txt`, the rules file and the settings file are kept, with a button to open it. Links open in the system browser.

## Risks / Trade-offs

- [The program's folder is read-only] → choices work for the session and the page says they could not be saved.
- [A user expects the language to change at once] → the note on the page; revisit if it causes confusion.

## Migration Plan

Additive.

## Open Questions

- None.
