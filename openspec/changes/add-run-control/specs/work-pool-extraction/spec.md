## MODIFIED Requirements

### Requirement: Terminate when a round makes no progress
The system SHALL repeat rounds until a round opens no container and attempts no set, and SHALL then run the quiescence steps (prompts, then final failure marking). The system SHALL open each container at most once. A cancellation request SHALL end the rounds at once, without the quiescence prompts, and finalization SHALL then follow the rules for a cancelled root (see `run-control`).

#### Scenario: Pool becomes quiescent
- **WHEN** a round opens no container and attempts no set
- **AND** no quiescence prompt unlocks a set
- **THEN** the loop SHALL stop and finalization SHALL begin

#### Scenario: Cancelled before quiescence
- **WHEN** cancellation is requested while containers are still pending
- **THEN** the loop SHALL stop without opening them
- **AND** no quiescence prompt SHALL be shown

### Requirement: Preserve every unresolved item before work cleanup
Before removing the run work directory, the system SHALL move every unresolved derived item to the output folder, preserving its relative path. This covers orphan continuation volumes, failed sets, password-failed, unsupported or empty archives, and depth-limited items. It does not cover a derived item whose reason is `cancelled`: such an item SHALL be removed with the work directory, because every source it descends from is kept and the next run produces it again (see `run-control`).

- The volumes of a failed set SHALL be placed together at the primary's output location.
- Unresolved and kept source items SHALL stay at their original location.
- If any move to the output folder fails, the system SHALL NOT remove the work directory, SHALL keep every source in the affected lineages, and SHALL report the work directory's path.

#### Scenario: Orphan continuation volume
- **WHEN** container `A.7z` yields `X.7z.002`
- **AND** no `X.7z.001` exists anywhere in the pool
- **THEN** `X.7z.002` SHALL exist in the output folder after the run

#### Scenario: Failed cross-container set is kept together
- **WHEN** set `X` with `A/X.7z.001` and `B/X.7z.002` is marked failed
- **THEN** both volumes SHALL be placed in the same output folder, at the primary's output location

#### Scenario: Move to output fails
- **WHEN** moving a final file to the output folder fails
- **THEN** the work directory SHALL still exist after the run
- **AND** no source in that file's lineage SHALL be deleted

#### Scenario: Reproduction of cross-container cloaked volumes
- **WHEN** `A.7z` yields `X.7z.002` and `B.rar` yields `X.7z.001删掉`
- **THEN** `X.7z.001删掉` SHALL be uncloaked to `X.7z.001`
- **AND** the set SHALL be assembled and extracted
- **AND** the extracted files SHALL be in the output folder
- **AND** no volume SHALL be deleted unless the set extracted successfully

#### Scenario: Inner archive left unfinished by a cancel
- **GIVEN** `outer.7z` yielded `inner.7z`, and the root is cancelled before `inner.7z` is opened
- **WHEN** the root is finalized
- **THEN** `inner.7z` SHALL NOT be in the output folder
- **AND** `outer.7z` SHALL be kept

#### Scenario: Password failure found before a cancel
- **GIVEN** `outer.7z` yielded `locked.7z`, which failed for a password, and the root is cancelled afterwards
- **WHEN** the root is finalized
- **THEN** `locked.7z` SHALL be in the output folder

### Requirement: Remove leftover work directories after a run
After a root's run, the system SHALL remove each leftover work directory it reported at startup, to the recycle bin unless permanent deletion was chosen. It SHALL keep a leftover while a rename-history entry still points into it or while the run that owns it is still running, and SHALL keep all of them when the run kept its own work directory or was cancelled.

#### Scenario: Leftover removed after the next run
- **GIVEN** a `temp.deepunzip-<run-id>` directory from an interrupted run exists in the input root
- **WHEN** a run of that root finishes and removes its own work directory
- **THEN** the leftover SHALL be moved to the recycle bin, or deleted with `--permanent-delete`
- **AND** the user SHALL be told about it

#### Scenario: Leftover still holding a source volume
- **GIVEN** a leftover work directory holds a source volume that could not be moved back
- **AND** its relocation entry is still in the rename history when the run finishes
- **WHEN** the run finishes
- **THEN** the leftover SHALL be kept

#### Scenario: Leftover of a run that is still going
- **GIVEN** another run on the same folder is still extracting into its work directory
- **WHEN** this run finishes first
- **THEN** that work directory SHALL be kept
- **AND** the user SHALL be told it belongs to a run that is still going

#### Scenario: This run keeps its own work directory
- **WHEN** a run keeps its own work directory (a move failed, or a volume could not be moved back)
- **THEN** every leftover work directory SHALL be kept

#### Scenario: This run was cancelled
- **WHEN** a run of the root is cancelled
- **THEN** every leftover work directory SHALL be kept
