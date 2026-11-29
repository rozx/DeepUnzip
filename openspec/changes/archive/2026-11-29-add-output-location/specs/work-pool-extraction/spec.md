## MODIFIED Requirements

### Requirement: One output folder and work directory per input root
For each input root, the system SHALL write extracted output to one output folder: `<root>/unzipped/` by default, or the folder chosen for that root. It SHALL create a run work directory inside that root. The system SHALL exclude both from the input scan, and SHALL report a leftover work directory from an interrupted run at startup.

A chosen output folder MAY be inside the input root or outside it, and SHALL be created when the first file is written to it. The system SHALL refuse a chosen output folder that:

- is the input root or a folder that contains the input root;
- is, or contains, a path given as input;
- is, or is inside, a folder under the input root whose name starts with `temp.deepunzip-`;
- is, or is inside, another input root of the same run, or is the output folder of another root;
- cannot be written.

Folders SHALL be compared as the same folder when they are the same place on disk, whatever spelling, letter case or symbolic link was used to name them; a folder that exists and one that does not SHALL NOT be treated as the same folder. The command line SHALL accept `--output DIR` only when the run has exactly one input root. A refused output folder, or `--output` with several roots, SHALL end the run with exit code 2 and a reason before any input is changed; with `--json` the output SHALL still contain `start`, an `error` with a machine-readable code, and `summary`.

Human output SHALL show the real output folder. In JSON output, a location inside an output folder that is outside the input root SHALL be an absolute path.

A file SHALL appear in the output folder under its final name only when it is complete, also when the output folder is on another volume.

#### Scenario: Two input roots
- **WHEN** the user passes `D:\a` and `E:\b`
- **THEN** output from `D:\a` SHALL be written under `D:\a\unzipped\`
- **AND** output from `E:\b` SHALL be written under `E:\b\unzipped\`

#### Scenario: Leftover work directory
- **WHEN** a `temp.deepunzip-<run-id>` directory from a previous run exists in the input root at startup
- **THEN** its files SHALL NOT be scanned as inputs
- **AND** the user SHALL be told about it

#### Scenario: Chosen folder outside the root
- **WHEN** the user runs `deepunzip D:\a --output E:\library`
- **THEN** output from `D:\a` SHALL be written under `E:\library\`
- **AND** `D:\a\unzipped\` SHALL NOT be created

#### Scenario: Chosen folder inside the root
- **GIVEN** `D:\a\done\` holds files from an earlier run
- **WHEN** the user runs `deepunzip D:\a --output D:\a\done`
- **THEN** the files in `D:\a\done\` SHALL NOT be scanned as inputs

#### Scenario: Output folder with several roots
- **WHEN** the user runs `deepunzip D:\a E:\b --output F:\out`
- **THEN** the run SHALL exit with code 2
- **AND** no input file SHALL be renamed, moved or deleted

#### Scenario: Output folder equal to the root
- **WHEN** the user runs `deepunzip D:\a --output D:\a`
- **THEN** the run SHALL exit with code 2

#### Scenario: Same folder under another spelling
- **GIVEN** `D:\link` is a symbolic link to `D:\a`
- **WHEN** the user runs `deepunzip D:\a --output D:\link`
- **THEN** the run SHALL exit with code 2

#### Scenario: Output folder contains the root
- **WHEN** the user runs `deepunzip D:\a\b --output D:\a`
- **THEN** the run SHALL exit with code 2

#### Scenario: Refused output folder under --json
- **WHEN** the user runs `deepunzip --json D:\a --output D:\a`
- **THEN** stdout SHALL contain a `start` event, an `error` event with a code for the refused output folder, and a final `summary` with `"exit": 2`

#### Scenario: Nothing to extract
- **GIVEN** `D:\a` holds no archive
- **WHEN** the user runs `deepunzip D:\a --output E:\library\new`
- **THEN** `E:\library\new` SHALL NOT be created

#### Scenario: Copy to another volume fails
- **GIVEN** the output folder is on another volume
- **WHEN** copying `movie.mkv` there fails halfway
- **THEN** no file named `movie.mkv` SHALL be left in the output folder
- **AND** the item SHALL be unresolved with reason "move failed"
