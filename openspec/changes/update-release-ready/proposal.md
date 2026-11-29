## Why

Release 3.0.0 is the first with two programs per target (ten packages), a graphical program whose tests skip themselves without the toolkit, one Python version (3.13), README screenshots of the window, and a maintainer who checks CI once, at release time, instead of after every push. The owner asked to update the release process itself for this major release.

## What Changes

- Before writing the notes, the skill syncs the implemented OpenSpec changes into the specs and archives them, in dependency order.
- After the version bump, the skill regenerates the README screenshots (terminal and window) with the project's tool and checks that they show no real path or name.
- The checks run the tests with and without the `gui` group, the type check, and the packaged-program self-check from source.
- After pushing, the skill waits for the CI run of that push and opens the PR only when it passed; when packaging, workflows or the Python version changed, it asks the maintainer whether to run the full five-target build first.
- Commit messages follow the maintainer's own rules for attribution.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `release-ready`: "Documentation and checks before the PR", "Labeled release PR"; a new requirement "OpenSpec changes archived before the notes".

## Impact

- `.claude/skills/release-ready/SKILL.md` (with its `.agents/skills/release-ready` link).
- Ships with 3.0.0.
