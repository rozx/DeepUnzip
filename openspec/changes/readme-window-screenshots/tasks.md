## 1. Tests first

- [x] 1.1 The demo folders hold only placeholder files; paths under the temporary folder are shown under `~`.
- [x] 1.2 `window` writes one PNG per language, the same bytes on a second run (skipped without the toolkit).
- [x] 1.3 Each README shows the window screenshot of its own language.

## 2. Implementation

- [x] 2.1 `scripts/generate_screenshots.py window`.
- [x] 2.2 `docs/images/window-<lang>.png`, generated.
- [x] 2.3 The five READMEs.

## 3. Validation

- [x] 3.1 Tests with and without the toolkit; `openspec validate readme-window-screenshots --strict`.
