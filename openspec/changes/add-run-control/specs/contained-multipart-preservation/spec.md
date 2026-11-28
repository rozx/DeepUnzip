## MODIFIED Requirements

### Requirement: Skipping recursion MUST NOT imply deletion
The system SHALL ensure that not opening a file, for whatever reason (continuation part, depth limit, unsupported format, password failure), never implicitly deletes it, unless the file is a consumed tool-created artifact.

One case is excepted: when an input root is cancelled, a file that came out of an archive and was left unfinished only because of the cancellation SHALL be removed with the work directory. Every source it descends from SHALL be kept, so the file can be produced again (see `run-control`).

#### Scenario: Work directory cleanup runs after the extraction loop
- **GIVEN** the extraction loop has terminated and the run work directory is about to be removed
- **WHEN** files in it were never opened or were never consumed
- **THEN** those files SHALL already have been moved to the output folder

#### Scenario: Unopened inner archive of a cancelled root
- **GIVEN** `outer.7z` yielded `inner.7z`, and the root is cancelled before `inner.7z` is opened
- **WHEN** the work directory is removed
- **THEN** `inner.7z` SHALL NOT be moved to the output folder
- **AND** `outer.7z` SHALL still exist at its original path
