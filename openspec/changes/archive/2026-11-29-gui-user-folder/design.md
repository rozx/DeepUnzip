## Context

`program_folder.program_folder()` is the one place every store asks for the folder of the user's files: the global password book (`PasswordBooks`), the user rules file (`cloak_rule_store`), and the graphical program's settings (`gui/settings_store.py`); the Settings page shows it. Today it is the folder of the executable, the folder that holds an app bundle, or the repository root. Tests replace it with a temporary folder (`tests/conftest.py`).

## Goals / Non-Goals

**Goals:**
- The graphical program can always save its files, wherever it is installed and whoever runs it.
- One place decides the folder; no store learns about platforms.

**Non-Goals:**
- Changing the console program's folder.
- Sharing one global password book between the console program and the graphical program.
- Moving files from an earlier location: no graphical program was released before.

## Decisions

### D1. One switch, made by the graphical program at its start
`program_folder.use_user_folder()` makes `program_folder()` return the per-user folder for the rest of the process. `app.main` calls it first, before the settings are read, in a normal start and in `--self-check`. The console program never calls it. The alternative, passing a folder to every store, would touch every caller of the stores for no gain: there is one folder per process.

### D2. The per-user folder
A pure function decides it from the platform, the environment and the home folder: macOS `~/Library/Application Support/DeepUnzip`; Windows `%APPDATA%\DeepUnzip` (the roaming application data folder, or `~\AppData\Roaming\DeepUnzip` without the variable); everything else `$XDG_CONFIG_HOME/deepunzip` when that variable is an absolute path, else `~/.config/deepunzip`. A source run of the graphical program uses it too: one rule for the graphical program, and the repository root stays the console program's.

### D3. The first save creates the folder
Starting the program creates nothing. A store that saves a file into the folder of the user's files creates the folder first when it is missing. A folder that cannot be created is a failed save, reported as every failed save is.

## Risks / Trade-offs

- [The console and graphical programs keep separate global password books] → said in the READMEs; a user who uses both can copy `passwords.txt`.
- [A developer's source run of the graphical program writes into their home folder] → expected for a program; tests replace the folder.
