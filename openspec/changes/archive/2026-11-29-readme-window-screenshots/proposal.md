## Why

Release 3.0.0 adds a graphical program, but the README shows only the terminal. The owner asked for README screenshots of the window, made the way the terminal screenshot is: by repository tooling, never by hand.

## What Changes

- `scripts/generate_screenshots.py window` renders the real window on Qt's offscreen platform in each of the five languages and writes `docs/images/window-<lang>.png`. It shows the Tasks page with folders of placeholder files queued and the overview of the first one. The folders are made in a temporary folder and shown under `~`, so no real file name or path appears.
- Each README shows the window screenshot of its own language above the terminal screenshot.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `readme-docs`: "Generated screenshots".

## Impact

- Code: `scripts/generate_screenshots.py` (`window`), `tests/test_screenshots.py`, `tests/test_docs.py`.
- Files: `docs/images/window-<lang>.png` (five).
- Documentation: the five READMEs (the screenshot section and the line that says how to regenerate it).
- Ships in 3.0.0.
