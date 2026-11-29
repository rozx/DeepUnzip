## Context

`externalize-cloak-rules` provides `cloak_rule_store`: the active rules, validation, save to the user rules file, restore built-ins, "differs from built-ins", and "test this file against this rule list". A rule has `name`, `priority` (higher first), `matching_type` (`both`, `filename`, `ext`), `type` (`7z`, `rar`, `zip`, `auto`, ...), `filename_pattern`, `ext_pattern` and `enabled`. The built-in set has 8 rules.

What a pattern is matched against depends on the matching type. For `both`, the name is split at its last dot: `filename_pattern` is matched against the part before it and `ext_pattern` against the part after it; with an empty `ext_pattern` the rule applies only to names without an extension and `filename_pattern` is matched against the whole name. For `filename`, `filename_pattern` is matched against the whole name. For `ext`, `ext_pattern` is matched against the part after the last dot. The capturing groups of a pattern supply the base name, and depending on the rule the original extension and the part number.

The store returns problems as values and emits nothing, so the page can call it on the interface thread while an extraction runs. The store reports four states: no user file, a user file saved with the current built-in rules, a user file saved with other built-in rules, and a user file that is not valid and not used. Testing a file has four outcomes: renamed by a named rule, renamed by the built-in name repair, not renamed, and "the rule list is not valid" with its problems.

Renames of files that came out of archives are not recorded and are final; only renames of source files are reverted when the source is kept.

## Goals / Non-Goals

**Goals:**
- Change, add, disable and reset rules without touching a file by hand.
- See the effect of the rules on a real file before saving.
- Never save a rule list the engine would reject.

**Non-Goals:**
- A visual builder for regular expressions.
- Editing the never-rename guards or the signature gate.
- Importing or sharing rule sets.
- Per-folder rules.

## Decisions

### D1. Edit a working copy, save the whole list
The page loads the active rules into a working copy. Edits change only the copy. Save validates the whole copy and writes it; leaving the page with unsaved edits asks whether to save or discard. This matches the store, which replaces the whole rule set.

### D2. Order is priority
The list is sorted by priority, highest first, ties in file order. There is no drag to reorder: changing the number is the one way to change the order, so the list always shows what the engine does.

### D3. Validation next to the field
The controller runs the store's validation on every edit and maps each problem to its rule and field: empty or duplicate name, non-integer priority, a pattern that does not compile (with the regular-expression error), a pattern missing for the matching type. Save is disabled while any rule is invalid.

### D4. Try a file uses the working copy and a real file
The test calls the store with the working copy and the chosen file, so unsaved edits can be tried. It needs a real file because the signature gate reads content. The page explains that: a name without an archive word must belong to a file that really is an archive. The result names the deciding rule, which is selected in the list.

### D5. Running roots are not affected
A root keeps the detector it was started with. The page says that saved rules apply to folders started from now on.

### D6. Field labels in plain words, by matching type
Labels say what the field is matched against for the selected matching type ("the part before the last dot" for `both`, "the whole file name" for `filename`), and what the capturing groups are used for, with the JSON key shown as secondary text. A field that the matching type does not use is disabled.

### D7. Built-in rules changed
When the store says the user file is based on older built-in rules, the page shows a note with two choices: keep the current list, or restore the built-in rules. Saving the list clears the note, because the saved file is then based on the current built-ins.

### D8. Restore goes to the recycle bin
The page always asks the store to move the user file to the recycle bin, whatever the deletion setting for extracted originals is, so a reset can be undone by hand.

### D9. A hint for broad rules
When neither pattern of an enabled rule contains `7z`, `rar` or `zip`, the page shows a hint that the rule also applies to files inside archives, whose renames are not undone. It is a hint, not a validation error.

## Risks / Trade-offs

- [A user saves a rule that renames too much] → the behaviour outside the rules still applies (proper names are skipped, and a file without an archive word in its name must be an archive by content), renames of sources are reverted when a source is kept, and Restore is one click. Renames of files that came out of archives are final; the hint in D9 says so.
- [A pattern that takes very long freezes "try a file", and a saved one stalls a run] → not prevented; rules are trusted local configuration. "Try a file" runs off the interface thread, which keeps the window responsive while the file is read, but not while a pattern is matched: the interpreter's regular-expression matcher does not let another thread run until the match ends, so a pattern with runaway backtracking holds the window for as long as it takes (measured: `^(a+)+$` on 27 letters and one more, about 2.5 seconds). Bounding that needs a separate process or a matcher with a timeout, which this change does not add.
- [A user file written by a newer version with fields this version does not know] → unknown fields are kept in the working copy and written back unchanged.
- [The program's folder is read-only] → Save shows the store's error; the working copy stays open.

## Migration Plan

Additive.

## Open Questions

- None.
