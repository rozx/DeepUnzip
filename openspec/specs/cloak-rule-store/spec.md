# cloak-rule-store Specification

## Purpose
TBD - created by archiving change externalize-cloak-rules. Update Purpose after archive.

## Requirements

### Requirement: Built-in rules and a user rules file
The system SHALL ship a built-in set of uncloaking rules. It SHALL also look for a user rules file named `cloaked_file_rules.json` in the program folder (see `cross-platform-runtime`), and SHALL NOT scan that file, or a temporary file left by an interrupted save of it, as input. When the user rules file exists and is valid, its rules SHALL be the complete active rule set and the built-in rules SHALL NOT be applied. When it does not exist, the built-in rules SHALL be the active rule set. If the built-in rules themselves cannot be loaded, the system SHALL report one warning and apply no rule; the name repair described below SHALL still work.

Active rules SHALL be applied in order of priority, highest first, rules of equal priority in file order, and a disabled rule SHALL NOT be applied. Every part of one extraction call, including the preview that finds the sibling volumes of a file passed as input, SHALL use the same active rule set, read once at the start of the call.

#### Scenario: No user file
- **WHEN** no `cloaked_file_rules.json` exists in the program folder
- **THEN** the built-in rules SHALL be used

#### Scenario: User file replaces the built-ins
- **GIVEN** a valid user rules file that holds one rule
- **WHEN** a folder is extracted
- **THEN** that rule SHALL be the only rule applied

#### Scenario: Edit survives a restart of a release package
- **GIVEN** the user saved a rule list while running a release package
- **WHEN** the program is started again
- **THEN** the saved rule list SHALL be the active rule set

#### Scenario: A file passed as input
- **GIVEN** a user rule that restores a disguise the built-in rules do not cover, and a folder with two volumes of one set disguised that way
- **WHEN** the user passes the first volume only
- **THEN** the second volume SHALL be found as its sibling and extracted with it

### Requirement: What makes a rule list valid
A user rules file SHALL be read as UTF-8, with or without a byte order mark. It SHALL be valid when it is a JSON object with a `rules` list and every rule in the list is valid. An empty list SHALL be valid and SHALL mean that no rule is applied. A rule SHALL be valid when all of these hold:

- `name` is a non-empty string that no other rule in the list has;
- `priority` is an integer, and not a boolean;
- `matching_type` is `both`, `filename` or `ext`;
- `type` is a non-empty string of ASCII letters and digits;
- `filename_pattern` and `ext_pattern` are strings that are valid regular expressions;
- for `both` and `filename`, `filename_pattern` is not empty and has at least one capturing group;
- for `ext`, `ext_pattern` is not empty; for `both`, `ext_pattern` may be empty, which means the file name has no extension;
- `enabled`, when present, is a boolean.

Keys the system does not know, in a rule or at the top level, SHALL NOT make the file invalid and SHALL be kept when the list is saved again. The built-in rules SHALL pass the same validation.

#### Scenario: Built-in rule with an empty extension pattern
- **WHEN** the built-in rules are validated
- **THEN** the rule of type `both` with an empty `ext_pattern` SHALL be valid

#### Scenario: Byte order mark
- **GIVEN** a user rules file saved by an editor that writes a byte order mark
- **WHEN** a folder is extracted
- **THEN** its rules SHALL be the active rule set

#### Scenario: Pattern without a capturing group
- **WHEN** a list holds a `filename` rule whose pattern is `^.+$`
- **THEN** the list SHALL be invalid, and the problem SHALL name the rule and the missing group

#### Scenario: Unknown key kept
- **GIVEN** a user rule with an extra key `note`
- **WHEN** the list is loaded and saved again
- **THEN** the rule SHALL still have `note` with the same value

### Requirement: Fall back to built-in rules when the user file is invalid
When the user rules file cannot be read or is not valid, the system SHALL use the built-in rules, SHALL report one warning per extraction call that names the file and the first problem, SHALL NOT change the file, and SHALL continue the run.

#### Scenario: Pattern does not compile
- **GIVEN** a user rules file in which one rule has the pattern `^(.+`
- **WHEN** a folder is extracted
- **THEN** the built-in rules SHALL be used
- **AND** a warning SHALL name the rule and the pattern problem
- **AND** the user rules file SHALL be unchanged

#### Scenario: Not JSON
- **GIVEN** a user rules file that is not valid JSON
- **WHEN** a folder is extracted
- **THEN** the run SHALL complete using the built-in rules

### Requirement: Save a validated rule list
The system SHALL be able to save a rule list to the user rules file. It SHALL validate the list first with the rules above and SHALL refuse to write an invalid list, returning which rule is invalid and why. It SHALL replace the file in one step, so that a run starting at the same moment reads either the old list or the new one. A save that cannot be written SHALL return an error and SHALL leave the previously active rules in effect. Validating, saving and loading through this interface SHALL NOT write anything into the output of a running extraction.

#### Scenario: Valid list
- **WHEN** a valid rule list is saved
- **THEN** `cloaked_file_rules.json` in the program folder SHALL hold that list
- **AND** the next extraction call SHALL use it

#### Scenario: Invalid list refused
- **WHEN** a rule list with two rules of the same name is saved
- **THEN** the user rules file SHALL NOT be written
- **AND** the duplicate name SHALL be reported

#### Scenario: Folder cannot be written
- **WHEN** a valid rule list is saved and the program folder is read-only
- **THEN** an error SHALL be returned
- **AND** the active rules SHALL be the ones in effect before the save

### Requirement: Restore the built-in rules
The system SHALL be able to restore the built-in rules by removing the user rules file, to the recycle bin or permanently as the caller chooses. A removal that fails SHALL be reported as a failure and SHALL leave the user rules in effect. Restoring when no user rules file exists SHALL succeed and change nothing.

#### Scenario: Reset
- **GIVEN** a user rules file is in effect
- **WHEN** the built-in rules are restored
- **THEN** no `cloaked_file_rules.json` SHALL remain in the program folder
- **AND** the next extraction call SHALL use the built-in rules

#### Scenario: Reset fails
- **WHEN** the user rules file cannot be removed
- **THEN** a failure SHALL be reported
- **AND** the user rules SHALL still be the active rule set

### Requirement: Tell the user when the built-in rules have changed
A saved user rules file SHALL record which built-in rule set was current when it was saved. The system SHALL be able to report one of four states: no user rules file; a user rules file in effect that was saved with the current built-in rules; a user rules file in effect that was saved with other built-in rules; a user rules file that is not valid and is not used. In the third state an extraction call SHALL say so once, as a notice, and SHALL still use the user rules. A user rules file that records no built-in rule set, such as one written by hand, SHALL NOT be reported as saved with other built-in rules. Saving a rule list SHALL record the current built-in rule set.

#### Scenario: Program upgraded
- **GIVEN** a user rules file saved with an earlier version, and a new version whose built-in rules differ
- **WHEN** a folder is extracted with the new version
- **THEN** the user rules SHALL be used
- **AND** one notice SHALL say that the built-in rules have changed since the file was saved

#### Scenario: File written by hand
- **GIVEN** a valid user rules file that records no built-in rule set
- **WHEN** a folder is extracted
- **THEN** the user rules SHALL be used and no notice about changed built-in rules SHALL appear

#### Scenario: Saving again
- **GIVEN** a user rules file that was saved with other built-in rules
- **WHEN** its rule list is saved again
- **THEN** the state SHALL be "saved with the current built-in rules"

### Requirement: Behaviour that no rule list can change
The system SHALL keep the following outside the rule set, and no rule list SHALL be able to turn them off:

- a file whose name is already a proper archive or volume name SHALL NOT be renamed;
- a rename decided by a rule SHALL, when the file's name does not contain `.7z`, `.rar` or `.zip`, be applied only if the file's content carries an archive signature; the file's name SHALL NOT count as that evidence;
- a name with stray characters inside its archive extension or part number SHALL be repaired to a volume name when the result is unambiguous, whether or not any rule matches. This name repair does not ask for a signature, because a volume after the first carries none. It SHALL read an archive extension only where the name has one: right after a dot, with no letter or digit going on after it, and with nothing between its letters but stray characters, which are neither a dot nor an ASCII letter or digit. The letters of an archive extension inside ordinary words SHALL NOT count, and a file whose name holds them SHALL NOT be renamed;
- a whole archive whose name goes on after `.7z`, `.rar` or `.zip` with junk that neither continues the extension (a letter or a digit) nor holds another extension (no dot anywhere in it) SHALL be renamed to end at that extension, whether or not any rule matches, but only if the file's content carries an archive signature: a whole archive always has one. For a name that ends at `.zip`, the zip end record at the end of the file SHALL count as that evidence as well, at the place where its own comment length says the file ends: the `.zip` file of a split zip is its last volume and has no signature at its start;
- a rename SHALL NOT produce a name that ends in `.auto`, SHALL NOT produce a path outside the folder the file is in, and SHALL NOT produce a numbered volume with the number zero, because numbered volumes start at 1; when a rule yields such a result the system SHALL refuse it and go on to the next rule, and then to the name repair.

#### Scenario: Catch-all user rule
- **GIVEN** a user rule that matches every file name
- **WHEN** a folder with `holiday.mp4` and `notes.7z` is extracted
- **THEN** `notes.7z` SHALL keep its name
- **AND** `holiday.mp4` SHALL NOT be renamed

#### Scenario: A name that only looks like an archive
- **GIVEN** a user rule that matches every file name, and a JPEG image named `photo.isolated.jpg`
- **WHEN** its folder is extracted
- **THEN** `photo.isolated.jpg` SHALL keep its name

#### Scenario: Repair without rules
- **GIVEN** a user rules file with an empty list
- **WHEN** a folder with `12.7z.0删02` is extracted
- **THEN** the file SHALL be renamed to `12.7z.002`

#### Scenario: Repair of a later volume without a signature
- **GIVEN** a file named `1.part2.r删ar` whose content carries no archive signature
- **WHEN** its folder is extracted
- **THEN** the file SHALL be renamed to `1.part2.rar`

#### Scenario: An archive word other than 7z, rar or zip
- **GIVEN** the built-in rules, and a text file named `backup.tar.1`
- **WHEN** its folder is extracted
- **THEN** `backup.tar.1` SHALL keep its name

#### Scenario: Junk after a whole archive's extension
- **GIVEN** a 7z archive named `11111.7z删除`
- **WHEN** its folder is extracted
- **THEN** the file SHALL be renamed to `11111.7z`

#### Scenario: The same name on a file that is not an archive
- **GIVEN** a text file named `11111.7z删除`
- **WHEN** its folder is extracted
- **THEN** the file SHALL keep its name

#### Scenario: Junk that ends in a real extension
- **GIVEN** an Android package named `MyApp.zip_v2.apk`
- **WHEN** its folder is extracted
- **THEN** the file SHALL keep its name

#### Scenario: Another extension after the archive extension
- **GIVEN** a zip archive named `notes.zip.txt`
- **WHEN** its folder is extracted
- **THEN** the file SHALL keep its name and SHALL still be opened as an archive

#### Scenario: A volume number split by the disguise
- **GIVEN** the built-in rules, and a file named `11111.7z.00删1`
- **WHEN** its folder is extracted
- **THEN** the file SHALL be renamed to `11111.7z.001`, and never to `11111.7z.000`

#### Scenario: A name that only yields volume zero
- **GIVEN** the built-in rules, and a file named `x.7z.00删除`
- **WHEN** its folder is extracted
- **THEN** the file SHALL keep its name

#### Scenario: Rule type with a path separator
- **WHEN** a rule list holds a rule whose `type` is `7z/../x`
- **THEN** the list SHALL be invalid

#### Scenario: Letters of an archive extension in ordinary words
- **GIVEN** a PNG image named `Zoo - Polar Bear Park (10).png`
- **WHEN** its folder is extracted
- **THEN** the file SHALL keep its name, and SHALL NOT become `Zoo - Polarar.r10`

#### Scenario: An archive word inside a longer word, after a dot
- **GIVEN** files named `my.guitar (123).mp3` and `notes.rare photo (123).jpg`
- **WHEN** their folder is extracted
- **THEN** both SHALL keep their names

#### Scenario: The extension is read after the dot
- **GIVEN** a file named `library.part2.r删ar`
- **WHEN** its folder is extracted
- **THEN** the file SHALL be renamed to `library.part2.rar`

#### Scenario: Last volume of a split zip with junk after its extension
- **GIVEN** `1.z01` to `1.z05`, and the last volume named `1.zip删除`, which has no signature at its start and ends with the zip end record
- **WHEN** their folder is extracted
- **THEN** the last volume SHALL be renamed to `1.zip`
- **AND** the six volumes SHALL be extracted as one set

#### Scenario: A zip end record that is not at the end
- **GIVEN** a file named `1.zip删除` that holds the bytes of a zip end record followed by other data, and no archive signature
- **WHEN** its folder is extracted
- **THEN** the file SHALL keep its name

### Requirement: Test a rule list against a real file
The system SHALL be able to report, for a given file and a given rule list, what would happen to the file: that a named rule would rename it and to what name, that the name repair would rename it and to what name, or that it would not be renamed. When the rule list itself is not valid, the answer SHALL be the list's problems instead, and the file SHALL NOT be examined. The reported name SHALL be the name before collision handling. The answer SHALL include every behaviour above, so it SHALL read the file's content when needed, and it SHALL NOT rename or change the file.

#### Scenario: A disguised volume
- **WHEN** `Concert.7z.001删除` is tested against the built-in rules
- **THEN** the answer SHALL be `Concert.7z.001` and the rule `cloaked_multipart_ext_digits_with_suffix`
- **AND** the file SHALL still be named `Concert.7z.001删除`

#### Scenario: Renamed by the name repair
- **WHEN** `12.7z.0删02` is tested against the built-in rules
- **THEN** the answer SHALL be `12.7z.002`, renamed by the name repair and by no rule

#### Scenario: An ordinary file
- **WHEN** `holiday.mp4` is tested against the built-in rules
- **THEN** the answer SHALL be that it would not be renamed

#### Scenario: An invalid rule list
- **WHEN** a file is tested against a rule list in which two rules have the same name
- **THEN** the answer SHALL be the duplicate-name problem
