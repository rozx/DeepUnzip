## MODIFIED Requirements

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
