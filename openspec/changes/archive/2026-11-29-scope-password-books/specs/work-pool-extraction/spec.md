## MODIFIED Requirements

### Requirement: Defer failed sets until quiescence
A multipart set whose assembly fails during the loop SHALL be deferred, not failed. It SHALL be retried only after a new volume with its key has entered the pool since its last attempt, or, when it failed for a password, after the input root's password list has grown since its last attempt. Only when the loop reaches quiescence, after any interactive prompt, SHALL a remaining deferred set be marked failed.

#### Scenario: Missing volume is inside another multipart set
- **WHEN** the input root contains `X.7z.001` and the set `Y.part1.rar` + `Y.part2.rar`
- **AND** extracting the set `Y` yields `X.7z.002`
- **AND** `X` is attempted before `Y`
- **THEN** `X` SHALL be deferred after its first attempt
- **AND** `X` SHALL be retried after `X.7z.002` enters the pool
- **AND** `X` SHALL extract successfully

#### Scenario: No retry without new volumes
- **WHEN** a deferred set's key receives no new volume in a round
- **AND** the input root's password list has not grown
- **THEN** the set SHALL NOT be attempted again in that round

#### Scenario: Retry after the password list grew
- **GIVEN** a complete set was deferred because every known password failed
- **WHEN** a password is added to the input root's list
- **THEN** the set SHALL be attempted again before the user is prompted for it

### Requirement: Prompt for a multipart password at most once per set
The system SHALL prompt the user for a multipart set's password at most once per run. It SHALL prompt only when all of these hold:

- the loop has reached quiescence;
- the set has a complete combination, with no missing index;
- at least one probe failed with a password-type error, and every other probe failed only for a missing volume (missing-volume failures carry no password information);
- the input root's password list has not grown since the set's last attempt.

A password the user enters SHALL be retried across the combinations in the same order, and SHALL be added to the input root's password list and saved to the chosen book (see `password-books`). When the user skips the prompt and the list grew while the prompt was open, the set SHALL be attempted once more before it is marked failed.

#### Scenario: Encrypted set with an unknown password
- **WHEN** at quiescence every combination of a complete set fails with a password-type error using every known password
- **AND** interactive mode is enabled
- **THEN** the user SHALL be prompted once for the set
- **AND** the entered password SHALL be tried against each combination in proximity order

#### Scenario: No prompt for an incomplete set
- **WHEN** a deferred set still has a missing volume index at quiescence
- **THEN** the user SHALL NOT be prompted for its password

### Requirement: Save a typed password as soon as it works
A password the user typed at a prompt SHALL be saved as soon as it opens an archive or a set, not at the end of the run. It SHALL be saved to the global book unless the caller chose the input root's folder book (see `password-books`).

#### Scenario: Run interrupted after a password was typed
- **WHEN** the user types a password that opens `A.7z`
- **AND** the run is interrupted while extracting `B.7z`
- **THEN** the password SHALL already be in `passwords.txt`
