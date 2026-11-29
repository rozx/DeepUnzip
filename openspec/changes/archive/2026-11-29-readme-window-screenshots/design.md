## Context

The terminal screenshot is rendered from recorded events and needs no 7-Zip. The graphical program's views render a view model; the overview of a waiting entry reads only names and sizes. The window can be built and grabbed on Qt's offscreen platform, as the toolkit tests do.

## Decisions

### D1. The overview of a queued folder, from placeholder files
The screenshot shows what the 3.0.0 window adds before anything runs: the queue and the overview of a folder (archives, multipart sets, a disguised name, the passwords it would try). The files are empty placeholders of fixed sizes made in a temporary folder; no 7-Zip is needed and nothing real is shown.

### D2. Paths are shown under `~`
The temporary folder differs from run to run and names the machine's user. The generator shows every path under it as `~/…`, for display only, so the image is the same on every run on one machine and names no one.

### D3. One window per language in one process
The language is set before a window is built, and views translate when they are built, so one process builds one window per language. The settings, rules and password files come from a temporary program folder.

## Risks / Trade-offs

- [Fonts differ between machines, so the PNG files differ between a Mac and a Linux machine] → identical runs are promised on one machine; the README shows whichever machine last generated them.
