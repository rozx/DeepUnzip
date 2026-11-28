## MODIFIED Requirements

### Requirement: Uncloak files surfaced by extraction
The system SHALL apply cloaked-name normalization to every file produced by extraction at any depth, using the same active rule set (the user rules file when it is valid, otherwise the built-in rules, see `cloak-rule-store`), priority order and collision handling as for input files. It SHALL do so before the file is classified and grouped.

#### Scenario: Cloaked primary inside a container
- **WHEN** container `B.rar` yields `X.7z.001删掉`
- **THEN** the file SHALL be renamed to `X.7z.001` before classification
- **AND** it SHALL take part in multipart assembly for key `X|7z`

#### Scenario: Collision with an already-normalized derived file
- **WHEN** extraction yields both `9.7z(1).001` and `9.7z.001` in the same folder
- **THEN** the normalized `9.7z.001` SHALL be preferred
- **AND** the cloaked duplicate SHALL be renamed to a unique name, as for input files
