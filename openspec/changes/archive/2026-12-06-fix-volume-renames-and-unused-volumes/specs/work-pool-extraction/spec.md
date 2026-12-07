## ADDED Requirements

### Requirement: Keep a volume that its set extracted without
After a set extracts successfully, a continuation volume that is still pending at the end of the run SHALL NOT be unresolved when the extracted set has a volume with the same key and the same index, and one of the set's volumes is from the folder the pending volume is in. Such a volume was not needed. A source volume SHALL be kept where it is and SHALL NOT be deleted; a derived volume SHALL be moved to the output folder. The system SHALL report each such volume with a notice that names the file, and it SHALL NOT make the exit code 1. A pending continuation volume in another folder, or with an index the extracted set does not have, SHALL be unresolved with reason "unmatched volume" as before. This requirement does not change the handling of byte-identical duplicates.

#### Scenario: A file with the name of a volume that is inside another archive
- **GIVEN** `in/X.7z.001`, a different file `in/X.7z.002` beside it, and `in/C.7z`, which holds the real `X.7z.002`
- **WHEN** the set extracts with the volume from `C.7z`
- **THEN** `in/X.7z.002` SHALL be kept in place, with reason "unused volume", and SHALL NOT be unresolved
- **AND** a notice SHALL name `X.7z.002`
- **AND** `in/X.7z.001` and `in/C.7z` SHALL be deleted

#### Scenario: The unused volume came out of a container
- **GIVEN** `A.7z` holds `X.7z.001` and a file `X.7z.002` that is not the set's volume, and `B.7z` holds the real `X.7z.002`
- **WHEN** the set extracts
- **THEN** the unused `X.7z.002` SHALL be moved to the output folder
- **AND** `A.7z` and `B.7z` SHALL be deleted

#### Scenario: Same number in another folder
- **GIVEN** a complete set `a/X.7z.001`, `a/X.7z.002`, and `b/X.7z.002` from another archive
- **WHEN** the set in `a` extracts
- **THEN** `b/X.7z.002` SHALL be unresolved with reason "unmatched volume"

#### Scenario: A number the set does not have
- **GIVEN** a complete set `X.7z.001`, `X.7z.002`, and an unrelated `X.7z.003` beside them
- **WHEN** the set extracts
- **THEN** `X.7z.003` SHALL be unresolved with reason "unmatched volume"
