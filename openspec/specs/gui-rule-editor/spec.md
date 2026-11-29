# gui-rule-editor Specification

## Purpose
TBD - created by archiving change add-gui-rule-editor. Update Purpose after archive.

## Requirements

### Requirement: Rename rules page
The window SHALL have a page that lists the active uncloaking rules in the order they are tried, highest priority first. Each entry SHALL show the rule's name, archive type, priority and whether it is enabled. The page SHALL say whether the built-in rules or a user rules file is in effect, and, when the user rules file was derived from older built-in rules, that the built-in rules have changed since, with the choice to keep the list or restore the built-in rules.

#### Scenario: Built-in rules
- **WHEN** no user rules file exists and the user opens the page
- **THEN** the 8 built-in rules SHALL be listed by priority
- **AND** the page SHALL say that the built-in rules are in effect

#### Scenario: Built-in rules changed after an upgrade
- **GIVEN** a user rules file that was saved with an earlier version whose built-in rules differ
- **WHEN** the user opens the page
- **THEN** the page SHALL say that the built-in rules have changed since the list was saved
- **AND** saving the list SHALL remove that note

### Requirement: Edit, create and delete rules
The user SHALL be able to change a rule's name, priority, matching type, archive type, file name pattern, extension pattern and enabled state, to create a rule, and to delete one. Edits SHALL change a working copy and SHALL NOT affect extraction until saved. Fields the editor does not know SHALL be kept unchanged. The editor SHALL say, for the selected matching type, what each pattern is matched against, and SHALL NOT offer a pattern field the matching type does not use, except while that field holds a pattern with a problem: validation checks both patterns whatever the matching type, so the field SHALL stay editable until the problem is fixed. For an enabled rule whose patterns name no archive type, it SHALL show a hint that the rule also renames files inside archives and that those renames are not undone.

#### Scenario: Disable a rule
- **WHEN** the user switches a rule off and saves
- **THEN** the user rules file SHALL hold that rule with `enabled` false
- **AND** the next folder that is started SHALL NOT apply it

#### Scenario: Unsaved edits
- **WHEN** the user changes a pattern and has not saved
- **THEN** a folder started at that moment SHALL use the rules as they were last saved

#### Scenario: Leave with unsaved edits
- **WHEN** the user leaves the page with unsaved edits
- **THEN** the window SHALL ask whether to save or discard them

#### Scenario: Close the window with unsaved edits
- **WHEN** the user closes the window while the page shows unsaved edits
- **THEN** the window SHALL ask whether to save or discard them before it closes
- **AND** it SHALL stay open when the user chooses to keep editing

### Requirement: Validate before saving
The page SHALL check the working copy with the rule store's validation after every edit, SHALL show each problem at the rule and field it belongs to, and SHALL NOT allow saving while any rule is invalid. A save that the store refuses or cannot write SHALL show the store's error and keep the working copy.

#### Scenario: Pattern does not compile
- **WHEN** the user types `^(.+` as a file name pattern
- **THEN** the field SHALL show the pattern error
- **AND** saving SHALL NOT be possible

#### Scenario: Duplicate name
- **WHEN** the user gives a rule the name of another rule
- **THEN** both the problem and the rule SHALL be indicated
- **AND** saving SHALL NOT be possible

### Requirement: Saved rules apply to folders started afterwards
Saving SHALL write the whole working copy to the user rules file. A root that is running SHALL keep the rules it started with, and the page SHALL say that saved rules apply to folders started from then on.

#### Scenario: Save during a run
- **GIVEN** `D:\a` is running
- **WHEN** the user saves a changed rule list
- **THEN** `D:\a` SHALL finish with the rules it started with
- **AND** a root started afterwards SHALL use the saved list

### Requirement: Restore the built-in rules
The page SHALL let the user restore the built-in rules. It SHALL ask for confirmation, move the user rules file to the recycle bin, and show the built-in rules. When the file cannot be removed it SHALL show the error and keep the current list.

#### Scenario: Restore
- **GIVEN** a user rules file with one rule is in effect
- **WHEN** the user restores the built-in rules and confirms
- **THEN** the page SHALL list the built-in rules
- **AND** no user rules file SHALL remain

### Requirement: Try a file
The page SHALL let the user choose a real file and SHALL show, for the working copy of the rules, one of three answers: the name the file would get and the rule that decides it; the name the file would get from the built-in name repair, which no rule decides; or that the file would not be renamed. While the working copy is not valid it SHALL show the working copy's problems instead of an answer. It SHALL NOT rename or change the file, and SHALL NOT add messages to a running entry. The page SHALL say that a real file is needed because a name without `.7z`, `.rar` or `.zip` is renamed only when the file's content is an archive.

#### Scenario: Disguised volume
- **WHEN** the user tries a file named `Concert.7z.001删除` with the built-in rules
- **THEN** the page SHALL show `Concert.7z.001` and the rule `cloaked_multipart_ext_digits_with_suffix`
- **AND** the file SHALL keep its name

#### Scenario: Unsaved rule
- **GIVEN** the user created a rule and has not saved it
- **WHEN** the user tries a file that only the new rule matches
- **THEN** the result SHALL name the new rule

#### Scenario: Renamed by the name repair
- **WHEN** the user tries a file named `12.7z.0删02`
- **THEN** the page SHALL show `12.7z.002` and say that the built-in name repair, not a rule, decides it

### Requirement: Report an invalid user rules file
When the user rules file on disk is invalid, the page SHALL say that the built-in rules are in effect, SHALL show the problem the store reported, and SHALL offer to restore the built-in rules. It SHALL NOT overwrite the invalid file unless the user saves or restores.

#### Scenario: Broken file
- **GIVEN** the user rules file is not valid JSON
- **WHEN** the user opens the page
- **THEN** the problem SHALL be shown
- **AND** the built-in rules SHALL be listed as the working copy
