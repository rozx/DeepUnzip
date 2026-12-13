<p align="center">
  <img src="icons/app_icon.svg" width="128" height="128" alt="DeepUnzip">
</p>

<h1 align="center">DeepUnzip</h1>

<p align="center">
  <a href="https://github.com/rozx/DeepUnzip/releases/latest"><img src="https://img.shields.io/github/v/release/rozx/DeepUnzip" alt="Release"></a>
  <a href="https://github.com/rozx/DeepUnzip/releases/latest"><img src="https://img.shields.io/github/release-date/rozx/DeepUnzip" alt="Release date"></a>
  <a href="https://github.com/rozx/DeepUnzip/releases"><img src="https://img.shields.io/github/downloads/rozx/DeepUnzip/total" alt="Downloads"></a>
  <a href="https://github.com/rozx/DeepUnzip/releases/latest"><img src="https://img.shields.io/github/downloads/rozx/DeepUnzip/latest/total" alt="Latest downloads"></a>
  <a href="https://github.com/rozx/DeepUnzip/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/rozx/DeepUnzip/ci.yml?branch=main&amp;label=CI" alt="CI"></a>
  <a href="https://github.com/rozx/DeepUnzip/stargazers"><img src="https://img.shields.io/github/stars/rozx/DeepUnzip" alt="Stars"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/rozx/DeepUnzip" alt="License"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey" alt="Platform">
</p>

[简体中文](README.md) | **English** | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md)

DeepUnzip extracts nested, password-protected, multipart and disguised archives in one pass.

## Demo

![The DeepUnzip window](docs/images/window-en.png)

The graphical program: drag folders into the window to queue them. Before you press Start, you can see what each folder holds and what will be done with it.

![DeepUnzip output](docs/images/terminal-en.svg)

The command-line program: the output of a real run. The folder holds one renamed volume; the other two volumes sit inside two other archives, one of them password-protected. DeepUnzip opens the outer archives, collects the three volumes, extracts them with the second password from the password book, and shows where each volume came from.

## What it solves

If you deal with archives often, you have probably run into these:

- Your downloads folder has piled up dozens of archives: game mods, asset packs, or the string of zip files a Google Takeout export comes in. Point DeepUnzip at the folder and it extracts all of them in one go; archives that extracted fine go to the recycle bin, the ones that didn't stay where they are.
- Everything from one forum, group or author uses the same handful of passwords. Put them in `passwords.txt` and DeepUnzip tries them in order, so you never type them again. Passwords you type during a run are added to the file too.
- Volumes downloaded from a forum, Discord or Telegram, from `.part1.rar` to `.part8.rar`, or a mail attachment split into `.zip`, `.z01` and `.z02` to get under the size limit. As long as they are somewhere under the folder you pass in, even in different subfolders, DeepUnzip finds the whole set before extracting it.
- Archives inside archives, such as a collection where every item was zipped on its own. DeepUnzip keeps opening them, level by level, until nothing is left to open.
- A `.zip` renamed to something like `.zip.txt` to get past a mail or chat attachment filter. DeepUnzip recognizes archives by their content, not their extension.

Doing this by hand means opening archives one by one, trying passwords, moving volumes around, and then working out which originals are safe to delete. DeepUnzip does it in one step, and before it deletes an original it checks that everything extracted from it was handled.

## Features

- Two programs that extract the same way: the graphical program (`deepunzip-gui`) has a queue, shows each folder before you start, can pause and cancel a run, and edits the password books and rename rules in the window; the command-line program (`deepunzip`) is for the terminal and scripts, with JSON output and clear exit codes.
- Opens nested archives level by level until there is nothing new to extract.
- Handles `.7z.001`, `.part1.rar`, `.rar` + `.r00`, `.zip` + `.z01` and other multipart formats. Volumes may be spread over different folders or hidden inside other archives.
- Tries the passwords in the password books in order. A password you type during a run is saved as soon as it opens a file.
- Restores mangled file names using rules you can extend. A file that ends up not extracting gets its original name back.
- Deletes an original only when everything extracted from it succeeded, and moves it to the recycle bin by default. Anything it cannot extract is kept, and the end of the run says why and where.
- Release packages bundle Python and 7-Zip 26.03, so there is nothing else to install.

## Quick start

Every system has two release packages (see Release packages); use whichever you prefer.

### Graphical program

1. Download the `deepunzip-gui-…` package for your system from [Releases](https://github.com/rozx/DeepUnzip/releases) and unpack it. On Windows and Linux the program is a single file that you can put anywhere.
2. Start it:
   - Windows: double-click `deepunzip-gui.exe`.
   - macOS: before the first start, remove the quarantine attribute (see FAQ), then open `DeepUnzip.app`.
   - Linux: run `./deepunzip-gui`.
3. Drag folders or archives into the window and click Start.

### Command-line program

1. Download the `deepunzip-…` package for your system from [Releases](https://github.com/rozx/DeepUnzip/releases) and unpack it.
2. Windows: drag the folders or archives you want to extract onto `deepunzip.exe`.
3. macOS / Linux: run it in a terminal (on macOS, remove the quarantine attribute before the first run as well):

   ```bash
   tar -xzf deepunzip-v3.3.0-macos-arm64.tar.gz
   ./deepunzip ~/Downloads/archives
   ```

By default, extracted files go to `unzipped/` inside the input folder.

## Usage

### Graphical program

- **Queue**: click "Add folder…" or "Add files…", or drag folders and files anywhere onto the window. Each folder is one entry in the queue; paths whose contents overlap (a folder and a file inside it, say) are merged into one entry, and the window tells you so.
- **Preview**: select a waiting entry, and its Overview lists how many archives and multipart sets the folder holds, which file names look disguised, how many passwords will be tried, and where the results will go. Nothing in the folder is touched before you press Start.
- **Run**: Start processes the waiting entries one after another. Pause takes effect when the current archive is done, and Resume carries on. Cancel stops at once: files already extracted still go to the output folder, and the originals of anything unfinished are kept, so a later run can process them again. The window title shows the progress, and when a password is needed or a batch ends, the taskbar button flashes (on macOS, the Dock icon bounces).
- **Passwords**: when no password works, the window asks in a dialog. Type a password and choose "Save to the global password book" or "Save to this folder's password book"; or skip this archive, or stop asking until the batch ends.
- **Results**: when an entry ends, its result is shown, with "Open output folder" and "Queue again".
- **Output location**: by default, `unzipped` inside each input folder. On the Settings page you can collect the results in one folder instead, where each input folder gets a folder of its own; before an entry starts, "Change…" picks a folder for that entry alone.
- **Removing**: the "×" on an entry, "Remove from queue" and "Clear" above the queue only take entries out of the queue; they touch no file.
- **Default archiver & quick open**: on the Settings page, the packaged app can be set or unset as the default extractor per common archive format (`.zip`, `.7z`, `.rar`, `.tar`, `.gz`/`.tgz`, `.bz2`/`.tbz2`, `.xz`/`.txz`) on macOS, Windows, and Linux without administrator privileges. You can also turn on automatic extraction when opening files from the system and automatic window close when everything resolves cleanly (any unresolved item, failure, or cancel keeps the window open).
- **Other pages**: Global passwords edits the global password book; Rename rules edits the rules that restore file names (see FAQ); Settings chooses the language, whether originals go to the recycle bin or are deleted, the default output location, and quick-open / default-archiver options.

### Command-line program

```text
deepunzip [options] <file or folder>...
```

A folder is processed with everything in it. If you pass a single volume, the other volumes of its set in the same folder come along, including renamed ones.

| Option | Effect |
| --- | --- |
| `--output DIR` | Write the extracted files to that folder instead of `unzipped/`; one input folder per run |
| `--permanent-delete`, `-pd` | Delete extracted originals instead of moving them to the recycle bin |
| `--json` | Print JSON lines for programs, and never ask a question |
| `--version`, `-v` | Show the version |
| `--help` | Show help |

When no password works, DeepUnzip asks: type a password, skip this archive, or skip every later password question. A typed password that opens a file is saved to the global password book.

The folder given to `--output` may be inside the input folder or on another drive. It must not be the input folder or contain it, and it must be writable; otherwise DeepUnzip ends with exit code 2 before touching any file. Files are always extracted into a work folder inside the input folder first, so the input folder's drive still needs enough free space. An output folder inside the input folder is treated as an ordinary folder by later runs without `--output`.

#### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Everything was extracted, or there was nothing to do |
| `1` | The run finished, but some items could not be extracted; their originals were kept |
| `2` | The run could not start: no 7-Zip, none of the given paths exists, the output folder cannot be used, or an error occurred |

#### Scripting

With `--json`, every line on standard output is one JSON object, and the last one is always `summary`:

```json
{"event": "summary", "schema_version": 1, "status": "partial", "files": 12, "output_dirs": ["D:\\Downloads\\unzipped"], "sources": {"deleted": 3, "kept": 1}, "duplicates_skipped": 0, "unresolved": [{"root": 1, "path": "locked.7z", "reason": "password"}], "exit": 1}
```

In `--json` mode DeepUnzip never asks for a password and never waits for Enter at the end. It doesn't ask either when standard input is not a terminal, for example in a scheduled task.

### Password books

Write one password per line in a `passwords.txt`. There are two kinds of password book:

- **Global password book**: the `passwords.txt` in the data folder (see the next section), used for every input folder.
- **Folder password book**: the `passwords.txt` in an input folder (or in the folder of an input file), used for that folder only.

DeepUnzip tries the empty password first, then the global passwords in order, then the folder's own passwords. When several folders are processed in one run, a folder's book is never tried on the others. Lines starting with `#` are comments; write a password that starts with `#` as `\#abc`. The file may be in UTF-8, GBK, Big5 or UTF-16.

In the graphical program, the Global passwords page edits the global book; select an entry in the queue, and its Folder passwords tab edits that folder's book and can move a password to the global book. Passwords are shown as plain text, every change is saved at once, and a password added during a run is used for the archives opened or retried after it.

The output never shows a password itself, only its number, such as "password #2".

### Data folder

The global password book, your own rename rules (`cloaked_file_rules.json`) and the graphical program's settings (`deepunzip-gui-settings.json`) live in the data folder. The two programs have different data folders, so each has its own global password book:

| Program | Data folder |
| --- | --- |
| Command-line program | The program's own folder (the repository root when run from source) |
| Graphical program, Windows | `%APPDATA%\DeepUnzip` |
| Graphical program, macOS | `~/Library/Application Support/DeepUnzip` |
| Graphical program, Linux | `~/.config/deepunzip` (`$XDG_CONFIG_HOME/deepunzip` when `XDG_CONFIG_HOME` is set) |

The graphical program's data folder is created by its first save, and About on the Settings page opens it. To use the command-line program's passwords in the graphical program too, copy that `passwords.txt` there.

### Language

The programs speak Simplified Chinese, Traditional Chinese, English, Japanese and Korean, following the system language and falling back to English. The environment variable `DEEPUNZIP_LANG` picks one: `zh`, `zh-TW`, `en`, `ja` or `ko`. The graphical program can also choose its language on the Settings page, applied at the next start; when the environment variable is set, it wins.

## How it works

1. Scan the input folder and restore mangled file names using the rules.
2. Work in rounds: each round opens one more level of every archive it can, and the extracted files join the next round.
3. Once the outer archives are open, assemble multipart sets: look for the other volumes in the folder of the first volume, then widen the search step by step, up to the input folder. Each candidate combination is screened by file sizes and 7z headers before 7-Zip checks it.
4. A password added during the run is used for the archives that follow, and multipart sets that failed on a password are retried with it.
5. The run ends when a round makes no progress. Extracted files move to the output folder, and so does anything extracted but not usable (an inner archive that won't open, an incomplete set of volumes). Files that were already in the input folder stay where they are.
6. An original is deleted only when everything extracted from it succeeded.

If a run is interrupted (by Ctrl+C or a crash, for example), run DeepUnzip on the same folder again: it puts moved volumes back, asks whether to undo the previous run's renames, and extracts again. Identical files already in the output folder are not saved twice, and the interrupted run's work folder is cleaned up when the new run finishes.

## Release packages

| Platform | Command-line program | Graphical program |
| --- | --- | --- |
| Windows x64 | `deepunzip-v3.3.0-windows-x64.zip` | `deepunzip-gui-v3.3.0-windows-x64.zip` |
| macOS Intel | `deepunzip-v3.3.0-macos-x64.tar.gz` | `deepunzip-gui-v3.3.0-macos-x64.tar.gz` |
| macOS Apple Silicon | `deepunzip-v3.3.0-macos-arm64.tar.gz` | `deepunzip-gui-v3.3.0-macos-arm64.tar.gz` |
| Linux x64 | `deepunzip-v3.3.0-linux-x64.tar.gz` | `deepunzip-gui-v3.3.0-linux-x64.tar.gz` |
| Linux ARM64 | `deepunzip-v3.3.0-linux-arm64.tar.gz` | `deepunzip-gui-v3.3.0-linux-arm64.tar.gz` |

Every package carries its own 7-Zip and license files; a graphical package also carries the license texts of Qt for Python (`licenses/pyside6/`). On Windows and Linux the graphical program is a single file: at each start it first unpacks its libraries into the temporary folder, so it takes a second or two longer to start. On macOS it is `DeepUnzip.app`. `SHA256SUMS` on the release page lists the checksums of all ten. The Linux packages are built on Ubuntu 24.04. See [7z/README.md](7z/README.md) for where 7-Zip comes from and its checksums.

See the [release notes](docs/releaseNotes/v3.3.0.md) for what changed in this version.

## FAQ

### Why were some originals not deleted?

Something extracted from them did not succeed, for example a wrong password or a missing volume. The list at the end of the run gives the reason and location of each item. Add the password or the volume and run again.

### Windows says "Windows protected your PC"

The program is not code-signed, so this may appear the first time you run it. Click "More info", then "Run anyway".

### macOS says the developer cannot be verified

The programs are not notarized. Before the first start, remove the quarantine attribute from the unpacked program in a terminal:

```bash
xattr -d com.apple.quarantine ./deepunzip        # command-line program
xattr -dr com.apple.quarantine DeepUnzip.app     # graphical program: -r covers the whole .app
```

### What does the graphical program need?

A desktop session. The graphical program is built with Qt for Python (PySide6 6.12.0); the table shows the minimums the toolkit publishes, not something measured on the release packages. The command-line program has none of these limits.

| System | Minimum |
| --- | --- |
| macOS | macOS 14 or later, Intel or Apple Silicon |
| Linux x64 | glibc 2.34 or later |
| Linux ARM64 | glibc 2.39 or later |

The Linux packages are built on Ubuntu 24.04, so an older distribution can lack a system library they need even when it meets the table.

### File names are mangled in a way the rules don't cover

The Rename rules page of the graphical program is the easiest way: create a rule, click "Choose a file…" to try it on a real file, and save once the result is right. Saved rules apply to folders started afterwards, and "Restore built-in rules" always takes you back to the defaults.

With the command-line program only, copy the built-in rules, [`deepunzip/config/cloaked_file_rules.json`](deepunzip/config/cloaked_file_rules.json), into the data folder (see Usage) and add a rule to the copy; the format is described in the "Renaming/Uncloaking rules" section of [AGENTS.md](AGENTS.md). That file replaces the built-in rules as a whole and survives an upgrade; if it has a mistake, DeepUnzip warns and uses the built-in rules.

To keep ordinary files safe, a file without `.7z`, `.rar` or `.zip` in its name is renamed only when its content really is an archive. New rules are welcome as contributions.

### A folder starting with `temp.deepunzip-` showed up

It is the work folder of a run that was interrupted. Run DeepUnzip on the same folder again: when that run finishes, it moves the old work folder to the recycle bin (or deletes it, if you chose permanent deletion). It is kept if it still holds a volume that could not be put back, or if another run is using it; the run then tells you where it is.

## Development

You need Python 3.13+ and [Poetry](https://python-poetry.org/).

```bash
git clone https://github.com/rozx/DeepUnzip.git
cd DeepUnzip
poetry install

poetry run deepunzip <file or folder>   # run from source; dz works too
poetry run pytest -q                     # run the tests
poetry run build                         # build the standalone command-line program for this platform into dist/

poetry install --with gui                # the graphical program needs the optional gui group
poetry run deepunzip-gui                 # run the graphical program from source
poetry run build --gui                   # build the graphical program for this platform into dist/
```

Build on the target system and architecture. Architecture, conventions and the release process are described in [AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md).

After changing the terminal output, regenerate the terminal screenshot above with `poetry run python -m scripts.generate_screenshots`; after changing the window, regenerate the window screenshot with `poetry run python -m scripts.generate_screenshots window` (needs the gui group).

## License and credits

DeepUnzip is released under the MIT license; see [LICENSE](LICENSE). Its extraction engine is [7-Zip](https://www.7-zip.org/), which ships with every package under its own license (GNU LGPL with the unRAR restriction). The graphical program is built with [Qt for Python](https://doc.qt.io/qtforpython-6/) (PySide6), used under the GNU LGPL v3; its license texts ship with every graphical package.

Author: [Rozx](https://github.com/rozx)
