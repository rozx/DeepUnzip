## Why

Disguised file names change with the sites that produce them, and a new disguise needs a new rule. Today that means editing a JSON file with regular expressions and guessing whether it works. With the rules stored in a file the user owns (`externalize-cloak-rules`), the graphical program can offer an editor that validates as you type and shows what a rule does to a real file.

## What Changes

- A **Rename rules** page in the navigation. It lists the active rules in the order they are tried, with their type, priority and an on/off switch.
- Selecting a rule opens its fields for editing: name, priority, matching type, archive type, and the two patterns. Problems are shown next to the field and block saving.
- Rules can be created and deleted.
- Saving writes the whole list to the user rules file. Runs that start after the save use it; a root that is running keeps the rules it started with.
- **Restore built-in rules** removes the user rules file after a confirmation.
- **Try a file**: the user picks a real file and sees the new name and the rule that decided it, or that it would not be renamed. Nothing is renamed.
- When the user rules file on disk is invalid, the page says so, shows the problem, and offers to restore the built-in rules.

Dependency order: after `externalize-cloak-rules` and `add-gui-app`.

## Capabilities

### New Capabilities
- `gui-rule-editor`: viewing, editing, testing and resetting the uncloaking rules in the graphical program.

### Modified Capabilities

None.

## Impact

- Code: `deepunzip/gui/` (controller and view for the page, the navigation entry); `deepunzip/modules/i18n.py`. The store API from `externalize-cloak-rules` is used as is.
- Tests: Qt-free controller tests.
- Documentation: the FAQ entry about adding a rule in the five READMEs, `AGENTS.md`.
