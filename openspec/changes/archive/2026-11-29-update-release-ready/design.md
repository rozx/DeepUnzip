## Context

The skill was written for one program and five packages. Release 3.0.0 showed the gaps: graphical tests that skip without PySide6 made a green run prove nothing about the window; CI was watched after every push, which the owner asked to stop; and OpenSpec changes had to be synced and archived by hand before the notes could be written from the specs.

## Decisions

### D1. Archive first, then write
The notes and the README are written from the specs, so the implemented changes are archived first; their unchecked tasks become "known issues and pending verification".

### D2. Screenshots after the bump
The window shows the version, so the screenshots are regenerated after the version bump, with the same tool the README names, and looked at before they are committed.

### D3. CI once, before the PR
The PR is the release; a red CI on its head would publish nothing after merge and need another PR. The skill waits for the run of its own push and offers the full build when the change makes it worth it.
