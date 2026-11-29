# run-control Specification

## Purpose
TBD - created by archiving change add-run-control. Update Purpose after archive.

## Requirements

### Requirement: Cancel a running extraction
A caller SHALL be able to request cancellation of a running extraction at any time. After a request the system SHALL NOT start another archive, set, classification or prompt, SHALL terminate the 7-Zip process that is running, whether it is extracting, classifying or probing and whether or not it reports progress, and SHALL NOT try the answer of a prompt that was open when the request arrived. A run without a control object SHALL behave as if no cancellation was ever requested.

A cancellation SHALL NOT be reported as a corrupt archive, a wrong password or an unsupported file, and SHALL NOT make the system try another password. An archive whose 7-Zip process ends at the moment of the request SHALL count as unfinished.

The phases that do not run 7-Zip (scanning the root, recovery, hashing volumes, moving results to the output folder, source cleanup) SHALL complete the step in progress before the cancellation takes effect.

#### Scenario: Cancel while a large archive is extracting
- **GIVEN** `big.7z` is being extracted and `next.7z` is pending
- **WHEN** cancellation is requested
- **THEN** the 7-Zip process extracting `big.7z` SHALL be terminated
- **AND** `next.7z` SHALL NOT be opened

#### Scenario: Cancel while 7-Zip prints nothing
- **GIVEN** 7-Zip is listing a large archive and has produced no output yet
- **WHEN** cancellation is requested
- **THEN** that process SHALL be terminated without waiting for output

#### Scenario: Cancel during a password prompt
- **GIVEN** a password prompt is waiting
- **WHEN** cancellation is requested and the prompt then returns a password
- **THEN** that password SHALL NOT be tried
- **AND** no further prompt SHALL be shown in that run

### Requirement: A cancelled root keeps what is finished and loses nothing
When an input root is cancelled, the system SHALL finish the root in an orderly state:

- source volumes that were moved for assembly SHALL be moved back;
- every file that was extracted before the request SHALL be tracked, also when the request arrived while the files of an archive were being taken in;
- every item that was not finished, including the archive being extracted or classified and every source that was not yet classified, SHALL be unresolved with reason `cancelled`; an item that already had another outcome SHALL keep it;
- a multipart set that was still waiting, whether for a volume or after its passwords failed, has no outcome yet and SHALL be `cancelled`; the remaining volumes of a set whose primary had already failed SHALL keep that set's outcome and SHALL be preserved together with it;
- files that were already final SHALL be moved to the output folder;
- an item that was extracted from an archive and is unresolved for any reason other than the cancellation SHALL be preserved in the output folder, as for any finished root;
- an item that was extracted from an archive and is unresolved with reason `cancelled` SHALL be removed with the work directory and SHALL NOT be copied to the output folder; the result SHALL still list it, with the source that will produce it again;
- the work directory SHALL be removed, unless an existing rule requires keeping it;
- a source SHALL be deleted only if it was consumed and none of its descendants is unresolved, so a source with a cancelled descendant SHALL be kept;
- renames of kept sources SHALL be reverted.

The result of the root SHALL say that it was cancelled when the extraction loop was left early because of the request, and SHALL NOT say so when the request arrived after the loop had ended.

#### Scenario: One archive done, one cancelled
- **GIVEN** `a.7z` was fully extracted and `b.7z` is being extracted
- **WHEN** cancellation is requested
- **THEN** the files from `a.7z` SHALL be in the output folder
- **AND** `a.7z` SHALL be deleted by the usual rule
- **AND** `b.7z` SHALL be kept and reported as unresolved with reason `cancelled`
- **AND** no `temp.deepunzip-*` directory SHALL remain in the input root

#### Scenario: Cancel during multipart assembly
- **GIVEN** source volumes of a set were moved into an assembly folder
- **WHEN** cancellation is requested during the extraction of the set
- **THEN** every moved source volume SHALL be back at its original path
- **AND** every volume of the set SHALL be kept

#### Scenario: Cancel while a nested archive is being classified
- **GIVEN** `outer.7z` yielded `inner.7z`, which is being classified
- **WHEN** cancellation is requested
- **THEN** `inner.7z` SHALL be unresolved with reason `cancelled` and SHALL NOT be treated as a regular file
- **AND** `outer.7z` SHALL be kept

#### Scenario: Cancel while extracted files are being taken in
- **GIVEN** `pack.7z` was extracted to twenty files and five of them have been classified
- **WHEN** cancellation is requested
- **THEN** all twenty files SHALL be tracked
- **AND** `pack.7z` SHALL be kept

#### Scenario: Unfinished inner archive is discarded
- **GIVEN** `outer.7z` yielded `inner.7z`, which was not opened before the request
- **WHEN** the root is cancelled
- **THEN** `inner.7z` SHALL NOT be in the output folder
- **AND** the result SHALL list `inner.7z` with reason `cancelled` and name `outer.7z` as the source that produces it
- **AND** `outer.7z` SHALL be kept

#### Scenario: Next run after a cancel
- **GIVEN** a root was cancelled while `inner.7z` from `outer.7z` was unfinished
- **WHEN** the root is extracted again and finishes
- **THEN** the output folder SHALL hold the files of `inner.7z` and no copy of `inner.7z` itself

#### Scenario: A set that was waiting for a password
- **GIVEN** the set `X.7z.001` + `X.7z.002` in the input folder failed with every known password and was waiting to be retried
- **WHEN** the root is cancelled
- **THEN** both volumes SHALL be reported with reason `cancelled`
- **AND** both SHALL still be in the input folder

#### Scenario: Cancel before a source was looked at
- **GIVEN** the input folder holds `a.7z` and `readme.txt`, and cancellation is requested while `a.7z` is being classified
- **WHEN** the root is finalized
- **THEN** `readme.txt` SHALL be reported with reason `cancelled` and SHALL be untouched

#### Scenario: Password failure known before the cancel
- **GIVEN** `locked.7z` from inside `outer.7z` already failed for a password
- **WHEN** the root is cancelled later
- **THEN** `locked.7z` SHALL be reported with reason password and preserved in the output folder

#### Scenario: Uncloaked source kept after cancel
- **GIVEN** `movie.7z.001删除` was renamed to `movie.7z.001`
- **WHEN** the root is cancelled before the set is extracted
- **THEN** the file SHALL be named `movie.7z.001删除` again

### Requirement: Do not start remaining input roots after a cancel
After a cancellation request the system SHALL NOT start an input root that has not started. Such a root SHALL NOT be scanned, renamed, or given a work directory.

#### Scenario: Three roots, cancel during the second
- **WHEN** cancellation is requested while the second of three input roots is running
- **THEN** the third root SHALL NOT be started
- **AND** no file in the third root SHALL be changed

### Requirement: Pause and resume between archives
A caller SHALL be able to pause a running extraction and resume it. A pause SHALL take effect when the archive or set being extracted has finished and its files have been taken in: the system SHALL NOT interrupt it and SHALL NOT start another archive, set or prompt until the run is resumed or cancelled. When the pause is reached at the end of an input root, that root SHALL be finalized, and the next root SHALL NOT be started until the run is resumed. A cancellation request SHALL be honoured while the run is pausing or paused.

#### Scenario: Pause during an archive
- **GIVEN** `a.7z` is being extracted and `b.7z` is pending
- **WHEN** a pause is requested
- **THEN** `a.7z` SHALL finish extracting
- **AND** `b.7z` SHALL NOT be opened until the run is resumed

#### Scenario: Pause during the last archive of a root
- **GIVEN** two input roots, and the last archive of the first is being extracted
- **WHEN** a pause is requested
- **THEN** the first root SHALL be finalized
- **AND** the second root SHALL NOT be scanned or changed until the run is resumed

#### Scenario: Resume
- **WHEN** a paused run is resumed
- **THEN** the run SHALL continue with the next pending archive
- **AND** its result SHALL be the same as an uninterrupted run

#### Scenario: Cancel while paused
- **WHEN** cancellation is requested while the run is paused
- **THEN** the root SHALL be finished as a cancelled root

### Requirement: Report control state as events
The system SHALL emit an event when a run has paused, when it has resumed, and when it leaves the extraction loop because of a cancellation, each naming the input root, from the thread that runs the extraction. A pause between two input roots SHALL name the root that is about to start. A cancellation that arrives between two input roots leaves no extraction loop and SHALL emit no event. Terminal, plain and JSON output SHALL ignore these events, and the JSON `schema_version` SHALL NOT change.

#### Scenario: Pause requested mid-archive
- **WHEN** a pause is requested while an archive is extracting
- **THEN** a paused event SHALL be emitted when that archive has finished
