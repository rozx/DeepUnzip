## Context

`package-gui-release` (v3.0.0) chose one folder for the graphical program on Windows and Linux, for start-up time and so that the toolkit's libraries stay replaceable files. The owner has now asked for a self-contained single file and accepted those costs. macOS keeps the app bundle: PyInstaller deprecates one-file mode inside an app bundle, and a bundle is already one item in Finder.

## Decisions

### One file on Windows and Linux, the app bundle on macOS

The generated spec for Windows and Linux puts `a.binaries` and `a.datas` into the `EXE` and has no `COLLECT`. UPX stays off: it is known to damage Qt's libraries. On macOS the spec is unchanged (`COLLECT` and `BUNDLE`).

### What "the installation" is for a one-file program

A one-file program has two places of its own: the executable file, which lies among the user's files, and the folder it unpacks into (`sys._MEIPASS`, a `_MEI…` folder in the temporary folder). The scan skips both, by place on disk, for every frozen one-file program, the console program too. Without this, a scan of the folder that holds the executable would classify it with 7-Zip (an executable can be opened as an archive) and could extract and recycle the program itself; a scan of the temporary folder could take the unpacked `base_library.zip` of the running program.

`program_folder.installation_paths()` returns the paths to skip: the one-folder package folder, or the app bundle, or for a one-file program the executable and the unpack folder. `installation_folder()` stays for the folder cases. A file passed as an input by itself is still taken, as for the folder cases.

The self-check's installation check accepts a program whose executable is in, or is, one of these paths.

### The window plug-in check

`smoke_test --gui-package` cannot see `platforms/qwindows.dll` or `platforms/libqxcb.so` in a one-file archive, because the plug-in is inside the executable. It reads the executable's table of contents with PyInstaller's `CArchiveReader` (a development dependency the release job has) and looks for the plug-in there.

### Licence

The toolkit is LGPL-3.0. Its libraries are still unpacked as separate dynamic libraries at each start, and DeepUnzip's source and build script are published under the MIT licence, so a user can rebuild the program with a modified toolkit (section 4(d)(0) of the LGPL: the Corresponding Application Code in a form suitable for relinking). The notice says so and names the build command. This is the project's reading, not legal advice.

## Risks

- Slower start, especially on Windows with real-time anti-virus scanning. Accepted.
- A process killed hard can leave a `_MEI…` folder in the temporary folder. PyInstaller removes it on a normal exit.
- Systems that mount the temporary folder `noexec` cannot start a one-file program. Rare on desktops; the console program already has this property.
