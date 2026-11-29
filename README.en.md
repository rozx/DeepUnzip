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

The graphical program: before you press Start, it shows how many archives each folder holds, how many multipart sets, which file names look disguised, and how many passwords it will try.

![DeepUnzip output](docs/images/terminal-en.svg)

This is the output of a real run. The folder holds one renamed volume; the other two volumes sit inside two other archives, one of them password-protected. DeepUnzip opens the outer archives, collects the three volumes, extracts them with the second password from the password book, and shows where each volume came from.

## What it solves

If you deal with archives often, you have probably run into these:

- Your downloads folder has piled up dozens of archives: game mods, asset packs, or the string of zip files a Google Takeout export comes in. Point DeepUnzip at the folder and it extracts all of them in one go; archives that extracted fine go to the recycle bin, the ones that didn't stay where they are.
- Everything from one forum, group or author uses the same handful of passwords. Put them in `passwords.txt` and DeepUnzip tries them in order, so you never type them again. Passwords you type during a run are added to the file too.
- Volumes downloaded from a forum, Discord or Telegram, from `.part1.rar` to `.part8.rar`, or a mail attachment split into `.zip`, `.z01` and `.z02` to get under the size limit. As long as they are somewhere under the folder you pass in, even in different subfolders, DeepUnzip finds the whole set before extracting it.
- Archives inside archives, such as a collection where every item was zipped on its own. DeepUnzip keeps opening them, level by level, until nothing is left to open.
- A `.zip` renamed to something like `.zip.txt` to get past a mail or chat attachment filter. DeepUnzip recognizes archives by their content, not their extension.

Doing this by hand means opening archives one by one, trying passwords, moving volumes around, and then working out which originals are safe to delete. DeepUnzip does it with one command, and before it deletes an original it checks that everything extracted from it was handled.

## Features

- Restores mangled file names using rules you can change: a `cloaked_file_rules.json` in the folder of your files (see Passwords) replaces the built-in rules. If a file ends up not extracting, its original name is put back.
- Handles `.7z.001`, `.part1.rar`, `.rar` + `.r00`, `.zip` + `.z01` and other multipart formats. Volumes may be spread over different folders or hidden inside other archives.
- Tries the passwords in `passwords.txt` in order. A password you type during a run is used for the archives that follow and saved as soon as it opens a file.
- Opens nested archives level by level until there is nothing new to extract.
- Deletes an original only when everything extracted from it succeeded, and moves it to the recycle bin by default. Anything it cannot extract is kept, and the final summary says why and where.
- Offers `--json` output and clear exit codes for scripts.
- Comes in two forms: a command-line program for the terminal and for scripts, and a graphical program (`deepunzip-gui`) with a queue, password lists and a rule editor.
- Release packages bundle Python and 7-Zip 26.03, so there is nothing else to install.

## Quick start

Every release has two packages for each system (see "Release packages" below): the graphical program, which opens a window, and the command-line program, for the terminal and for scripts. Both extract in the same way.

### Graphical program

1. Download `deepunzip-gui-…` for your system from [Releases](https://github.com/rozx/DeepUnzip/releases) and unpack it. Keep the unpacked files together: the program cannot run without the folders that come with it.
2. Start it:
   - Windows: double-click `deepunzip-gui.exe` in the `deepunzip-gui` folder.
   - macOS: remove the quarantine attribute first (see the FAQ), then open `DeepUnzip.app`.
   - Linux: run `deepunzip-gui/deepunzip-gui`.
3. Drop folders or archives on the window, or use **Add folder…** and **Add files…**, then press **Start**.

Extracted files go into an `unzipped` folder inside each input folder. To put them somewhere else, select a folder in the queue and use **Change…** before you press Start, or choose one folder for everything on the **Settings** page; each input folder then gets a folder of its own there. **×** on an entry, or **Clear** above the queue, removes entries that are not running; no file is changed.

### Command-line program

1. Download `deepunzip-…` for your system from [Releases](https://github.com/rozx/DeepUnzip/releases).
2. Windows: unpack the `.zip`, then drag the folder or archives onto `deepunzip.exe`.
3. macOS / Linux: unpack the `.tar.gz` and run it in a terminal:

   ```bash
   tar -xzf deepunzip-v3.0.0-macos-arm64.tar.gz
   ./deepunzip ~/Downloads/archives
   ```

With either program, extracted files go by default to `unzipped/` inside the folder you gave it.

## Usage

```text
deepunzip [options] <file or folder>...
```

A folder is processed with everything in it. If you pass a single volume, the other volumes of its set in the same folder come along, including renamed ones. Output goes to `unzipped/` in the input folder (or the folder that holds the input file), unless you choose another folder with `--output`.

| Option | Effect |
| --- | --- |
| `--permanent-delete`, `-pd` | Delete extracted originals instead of moving them to the recycle bin |
| `--json` | Write JSON lines for programs and never ask anything |
| `--output DIR` | Write the extracted files to `DIR` instead of `unzipped/`; only with one input folder |
| `--version`, `-v` | Show the version |
| `--help` | Show help |

### Output folder

By default the extracted files go to `unzipped/` in the input folder. `--output DIR` sends them to another folder, inside the input folder or anywhere else, such as another drive. The folder is created when the first file is written to it.

- `--output` works with one input folder per run. With several input folders the run ends with exit code 2, because their files would be mixed in one folder.
- The folder is refused before anything is touched, and the run ends with exit code 2, when it is the input folder or contains it, is or contains one of the given paths, lies in a work folder whose name starts with `temp.deepunzip-`, or cannot be written. Another spelling, letter case or symbolic link of a folder is the same folder.
- Extraction still needs free space on the drive of the input folder: files are extracted into a work folder there and moved to the output folder at the end. An output folder on another drive does not relieve a full input drive.
- An output folder inside the input folder is left out of the input only in a run that names it with `--output`. A later run without the option treats it as an ordinary folder and extracts the archives in it.

### Passwords

Write one password per line in `passwords.txt`. There are two kinds of password book:

- the global book: `passwords.txt` in the folder of your files, used for every input folder. For the command-line program that is the program's own folder (the project root when running from source). The graphical program, wherever it is installed, uses a folder of yours: `~/Library/Application Support/DeepUnzip` on macOS, `%APPDATA%\DeepUnzip` on Windows, `~/.config/deepunzip` on Linux; its Settings page shows that folder and opens it. So the two programs keep separate global books;
- a folder book: `passwords.txt` in the input folder (or the folder that holds the input file), used for that folder only.

When several folders are processed in one run, each folder is tried with the global book and its own book; another folder's book is not used. Global passwords are tried first, then the folder's passwords.

The empty password is always tried first. Lines starting with `#` are comments; write a password that starts with `#` as `\#abc`. The file may be UTF-8, GBK, Big5 or UTF-16.

When no password works, DeepUnzip asks whether to enter a password, skip this archive, or skip all further password questions. A password you enter that opens a file is appended to the global book. The output never shows a password, only its position, such as "password #2".

In the graphical program (`deepunzip-gui`) both books can be edited in place. Select a folder on the Tasks page: its Folder passwords tab shows that folder's book, where you can add a password, remove one, or move one to the global book. The Global passwords page shows the global book, where you can add and remove passwords; removing asks first. Passwords are shown as plain text, and every change is saved at once. A password added while a folder is being extracted is tried on the archives that are opened or retried after that. When a password has to be typed during a run, the window asks in a dialog, where you choose "Save to the global password book" or "Save to this folder's password book". The number in front of a password is its current position; after the list has changed, the numbers in the result of a finished folder may no longer match it.

### Language

The output is available in English, Simplified Chinese, Traditional Chinese, Japanese and Korean. It follows the system UI language, and systems in any other language get English. Set the `DEEPUNZIP_LANG` environment variable to `en`, `zh`, `zh-TW`, `ja` or `ko` to choose.

The graphical program (`deepunzip-gui`) has a Settings page where you choose the language: follow the system, or one of the five. Its order is the `DEEPUNZIP_LANG` environment variable first, then the language saved on that page, then the system UI language, then English. A changed language applies the next time the program starts. The choice is kept in `deepunzip-gui-settings.json` in the folder of your files (see Passwords); the command-line program never reads that file.

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Everything was extracted, or there was nothing to do |
| `1` | The run finished, but some items could not be extracted; their originals are kept |
| `2` | Could not run: 7-Zip is missing, none of the given paths exists, the output folder cannot be used, or an error occurred |

### Scripting

With `--json`, every line on standard output is a JSON object, and the last one is always `summary`:

```json
{"event": "summary", "schema_version": 1, "status": "partial", "files": 12, "output_dirs": ["D:\\Downloads\\unzipped"], "sources": {"deleted": 3, "kept": 1}, "duplicates_skipped": 0, "unresolved": [{"root": 1, "path": "locked.7z", "reason": "password"}], "exit": 1}
```

In `--json` mode DeepUnzip never asks for a password and never waits for Enter at the end. It doesn't ask either when standard input is not a terminal, for example in a scheduled task.

## How it works

1. Scan the input folder and restore mangled file names using the rules.
2. Work in rounds. Each round opens one more level of every archive it can, and the extracted files join the next round.
3. Once the outer archives are open, assemble multipart sets. DeepUnzip first looks for the other volumes in the folder of the first volume, then widens the search to the enclosing folders, up to the input folder. Each candidate combination is screened by file sizes and 7z headers before 7-Zip checks it.
4. A password typed during the run is used for the archives that follow, and multipart sets that failed on a password are retried with it.
5. The run ends when a round makes no progress. Extracted files move to `unzipped/` (or the folder chosen with `--output`). Anything extracted from an archive but not usable (an inner archive that won't open, an incomplete set of volumes) goes there as well; files that were already in the input folder stay where they are.
6. An original is deleted only when everything extracted from it succeeded.

If a run is interrupted, the next run puts moved volumes back where they were, asks whether to undo the previous run's renames, and extracts again. Identical files already in `unzipped/` are not copied twice, and the interrupted run's work folder is cleaned up when the new run finishes.

## Release packages

| Platform | Command-line program | Graphical program |
| --- | --- | --- |
| Windows x64 | `deepunzip-v3.0.0-windows-x64.zip` | `deepunzip-gui-v3.0.0-windows-x64.zip` |
| macOS Intel | `deepunzip-v3.0.0-macos-x64.tar.gz` | `deepunzip-gui-v3.0.0-macos-x64.tar.gz` |
| macOS Apple Silicon | `deepunzip-v3.0.0-macos-arm64.tar.gz` | `deepunzip-gui-v3.0.0-macos-arm64.tar.gz` |
| Linux x64 | `deepunzip-v3.0.0-linux-x64.tar.gz` | `deepunzip-gui-v3.0.0-linux-x64.tar.gz` |
| Linux ARM64 | `deepunzip-v3.0.0-linux-arm64.tar.gz` | `deepunzip-gui-v3.0.0-linux-arm64.tar.gz` |

Each package contains the program, the bundled 7-Zip and the license files; the release page also has `SHA256SUMS`, which lists all ten archives. A graphical package unpacks to a `deepunzip-gui` folder (to `DeepUnzip.app` on macOS) and also carries the license texts of its graphical toolkit, Qt for Python, in `licenses/pyside6/`. The Linux builds are made on Ubuntu 24.04. The programs are not code-signed, and the macOS builds are not notarized. See [7z/README.md](7z/README.md) for where 7-Zip comes from and its checksums.

See the [release notes](docs/releaseNotes/v3.0.0.md) for what changed in this version.

## FAQ

### Why were some originals not deleted?

Something extracted from them did not succeed, for example a wrong password or a missing volume. The list at the end of the run gives the reason and location of each item. Add the password or the volume and run again.

### Windows says "Windows protected your PC"

The program is not code-signed, so this may appear the first time you run it. Click "More info", then "Run anyway".

### macOS says the developer cannot be verified

The programs are not notarized. In a terminal, run `xattr -d com.apple.quarantine ./deepunzip` for the command-line program, or `xattr -dr com.apple.quarantine DeepUnzip.app` for the graphical program, then start it again.

For the graphical program, do this before you open it for the first time.

### What does the graphical program need?

A desktop session and one of the systems below. This applies to the graphical package only; the command-line package does not contain the graphical toolkit. The graphical program is built with Qt for Python (PySide6 6.12.0), and these are the minimums the toolkit itself publishes for that version, not something measured on the DeepUnzip package:

| System | Minimum published by the toolkit |
| --- | --- |
| Windows | x64 |
| macOS | macOS 14 or later, Intel or Apple Silicon |
| Linux x64 | glibc 2.34 or later |
| Linux ARM64 | glibc 2.39 or later |

The Linux packages are built on Ubuntu 24.04, so an older system can lack something they need even when it meets the toolkit's minimum.

On macOS, remove the quarantine attribute before the first start (see "macOS says the developer cannot be verified" above). On Windows, the first start may show the same "Windows protected your PC" notice as the command-line program.

### File names are mangled in a way the rules don't cover

The easiest way is the **Rename rules** page of the graphical program (`deepunzip-gui`): create a rule, try it on a real file, and save it once the result is right. Saved rules apply to folders started afterwards. Without the graphical program, edit the file yourself as follows.

Copy the built-in rules, [`deepunzip/config/cloaked_file_rules.json`](deepunzip/config/cloaked_file_rules.json), into the folder of your files (see Passwords), keep the name `cloaked_file_rules.json`, and add a rule to the copy; the format is described in the "Renaming/Uncloaking rules" section of [AGENTS.md](AGENTS.md). That file replaces the built-in rules as a whole and survives an upgrade; if it has a mistake, DeepUnzip warns and uses the built-in rules. A file without `.7z`, `.rar` or `.zip` in its name is renamed only when its content really is an archive. New rules are welcome as contributions.

### A folder starting with `temp.deepunzip-` showed up

It is the work folder of a run that was interrupted. Run DeepUnzip on the same folder again: when that run finishes, it moves the old work folder to the recycle bin (or deletes it with `--permanent-delete`). It is kept if it still holds one of your original volumes, if another DeepUnzip run is still using it, or if the new run has to keep its own work folder too; the run then tells you where it is.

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
