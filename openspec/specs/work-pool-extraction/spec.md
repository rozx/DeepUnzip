# work-pool-extraction Specification

## Purpose
Extract everything under an input root in rounds until nothing changes, assembling multipart sets from volumes found anywhere in the root.

## Requirements

### Requirement: Uniform processing of input and extracted files
The system SHALL keep one work pool per input root. An input root is a folder passed on the command line, or the parent folder of a file passed; a root nested inside another root is merged into the outer one. Every file found under an input root by the input scan, and every file extracted from such a file at any depth, SHALL be placed into that root's pool. Each newly added item SHALL be uncloaked, classified and grouped by the same rules, whichever directory, container or depth it came from. Items of different pools SHALL never be grouped, combined or moved between roots.

#### Scenario: Extracted file is classified like an input file
- **WHEN** a container is opened and yields `inner.rar`
- **THEN** `inner.rar` SHALL be added to the pool and classified with the same rules as a top-level `inner.rar`
- **AND** it SHALL be opened in a later round if it is a container

#### Scenario: Separate pools for separate input roots
- **WHEN** the user passes `D:\a\X.7z.001` and `E:\b\X.7z.002`
- **THEN** `D:\a` and `E:\b` SHALL be processed as two separate pools
- **AND** the two files SHALL NOT be combined into one set
- **AND** no file SHALL be moved between `D:` and `E:`

#### Scenario: Result does not depend on processing order
- **WHEN** the same set of containers is processed in two different orders
- **THEN** the set of files in the output folder and the set of deleted sources SHALL be identical

### Requirement: Leave source regular files in place
A source item that is not an archive or multipart volume (for example `readme.txt` or an image next to the archives) SHALL be kept at its original path. It SHALL NOT be moved to the output folder and SHALL NOT be deleted.

#### Scenario: Readme next to an archive
- **WHEN** the input root contains `A.7z` and `readme.txt`
- **AND** `A.7z` extracts successfully
- **THEN** `readme.txt` SHALL still exist at its original path
- **AND** no copy of it SHALL be created in the output folder

### Requirement: Classify multipart names before archive validation
The system SHALL classify a file whose name matches the multipart primary or continuation patterns as a multipart volume, without requiring archive validation. Archive validation (`is_valid_archive`) SHALL decide only between container and regular file for the remaining items.

#### Scenario: Lone first volume
- **WHEN** a container yields `X.7z.001`, and 7-Zip would list it alone as a one-volume `Split`
- **THEN** `X.7z.001` SHALL be classified as a multipart primary candidate
- **AND** it SHALL NOT be treated as a regular file

### Requirement: Open containers one level at a time
The system SHALL extract each container one level deep into its own folder under the run work directory, and SHALL return the extracted files to the pool instead of recursing into them inside the same extraction call. Each attempt SHALL extract into a fresh folder, and that folder SHALL be discarded if the attempt fails.

#### Scenario: Nested container is deferred to the pool
- **WHEN** container `A.7z` is opened and contains `B.zip` and `readme.txt`
- **THEN** `B.zip` and `readme.txt` SHALL be added to the pool
- **AND** `B.zip` SHALL NOT be opened until the next round

#### Scenario: Failed attempt leaves no partial output
- **WHEN** opening a container fails part-way, after some files were written
- **THEN** none of those files SHALL enter the pool or reach the output folder

### Requirement: Defer containers that fail for missing volumes
When opening a container fails because 7-Zip reports a missing or unexpected-end volume, the system SHALL treat the item as a multipart primary candidate awaiting volumes. It SHALL NOT mark the item as failed, and SHALL NOT keep trying further passwords for that error. An unresolved item with an ambiguous primary extension (`.rar`, `.zip`, `.zipx`, `.arj`, `.ace`) SHALL return to pending as a multipart primary when a continuation with its key later enters the pool.

#### Scenario: Standalone-looking RAR whose next volume is inside another container
- **WHEN** input `X.rar` fails to open because a volume is missing
- **AND** container `B.7z`, opened in the same or a later round, yields `X.r00`
- **THEN** `X.rar` and `X.r00` SHALL be assembled as a multipart set
- **AND** `X.rar` SHALL NOT be reported as a failed archive

#### Scenario: Spanned ZIP opened alone fails as not-an-archive
- **WHEN** input `X.zip` fails to open with a "cannot open as archive" error and becomes unresolved
- **AND** a later container yields `X.z01`
- **THEN** `X.zip` SHALL return to pending as the primary of set `X|zip`

### Requirement: Assemble multipart sets only after containers are exhausted
The system SHALL attempt multipart assembly only in a round in which no container in the pool is still pending.

#### Scenario: Volume surfaced by a later container
- **WHEN** the pool contains `X.7z.001` and an unopened container `C.rar`
- **AND** `C.rar` contains `X.7z.002`
- **THEN** the system SHALL open `C.rar` before attempting to extract `X.7z.001`
- **AND** extraction of `X.7z.001` SHALL include `X.7z.002`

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

### Requirement: Multipart assembly by widening scope
For each multipart key (base name and format family) that has a primary candidate, the system SHALL search for a working volume combination in progressively wider scopes:

1. The primary's own folder.
2. The primary's own folder and its whole subtree.
3. Each ancestor folder's subtree in turn, up to and including the input root.

The search SHALL NOT go above the input root. Candidates SHALL be pool items only; files on disk that are not in the pool SHALL never be used. Within a scope, the system SHALL try combinations of one volume per index from the contiguous range present in that scope, ordered by proximity to the primary and then by path. It SHALL stop at the first combination that extracts successfully.

#### Scenario: Complete set in the primary's folder
- **WHEN** `X.7z.001` and `X.7z.002` are in the same folder
- **THEN** that combination SHALL be tried first, and no wider scope SHALL be searched if it succeeds

#### Scenario: Source primary with its continuation inside a container
- **WHEN** source `X.7z.001` is in the input root
- **AND** container `A.rar` (also in the root) yields `X.7z.002` into the run work directory
- **THEN** the subtree scope of the input root SHALL yield the combination (`X.7z.001`, `<work>/A/X.7z.002`)
- **AND** the set SHALL be extracted successfully

#### Scenario: Volumes split across sibling containers
- **WHEN** `X.7z.001` was extracted into `<work>/A/` and `X.7z.002` into `<work>/B/`
- **THEN** neither the primary's folder nor its subtree SHALL yield a `.002`
- **AND** the parent scope `<work>/` SHALL yield the combination (`A/X.7z.001`, `B/X.7z.002`)
- **AND** the set SHALL be extracted successfully

#### Scenario: Search stops at the input root
- **WHEN** the input root is `D:\in` and contains `X.7z.001`
- **AND** `X.7z.002` exists only in `D:\` (outside the input root)
- **THEN** no scope SHALL include `D:\X.7z.002`
- **AND** the set SHALL be marked failed at quiescence

#### Scenario: Unscanned file on disk is not used
- **WHEN** the user passes only `D:\Downloads\X.7z.001` (with no sibling volumes)
- **AND** `D:\Downloads\old\X.7z.002` exists on disk but was not scanned
- **THEN** `D:\Downloads\old\X.7z.002` SHALL NOT be used in any combination

#### Scenario: Two different sets share a name
- **WHEN** the pool contains two `X.7z.001` primaries and two `X.7z.002` volumes from four different containers
- **AND** only two specific pairings are valid archives
- **THEN** the system SHALL find a valid pairing for one primary
- **AND** the remaining primary and volume SHALL stay pending and SHALL be assembled in a later attempt

### Requirement: Assemble each attempt in an isolated folder
The system SHALL run every assembly attempt in a fresh assembly folder under the run work directory that contains exactly the chosen volumes, so that 7-Zip cannot pick up a non-chosen volume of the same name. Each source volume moved into the assembly folder SHALL be moved back to its original location after the attempt, whether the attempt succeeds or fails.

#### Scenario: Non-chosen same-name volume next to the primary
- **WHEN** the combination being tried is (`in/X.7z.001`, `<work>/B/X.7z.002`)
- **AND** a different `in/X.7z.002` exists next to the primary
- **THEN** 7-Zip SHALL see only `X.7z.001` and the volume from `<work>/B/`

#### Scenario: Source volume returns after a successful attempt
- **WHEN** source volume `in/sub/X.7z.002` is used in a successful combination
- **THEN** after the attempt it SHALL be back at `in/sub/X.7z.002`
- **AND** any deletion of it SHALL happen at that path

### Requirement: Never consume a volume 7-Zip did not use
When a probe reports that 7-Zip used fewer volumes than the combination holds, the system SHALL NOT mark the unused volumes as consumed:

- if more than one volume was used, it SHALL retry with only the used volumes;
- if only an ambiguous primary (`.rar`, `.zip`, `.zipx`, `.arj`, `.ace`) was used, it SHALL reject the combination.

An ambiguous primary whose set fails, and that was never opened as a single container, SHALL then be opened as a single container.

#### Scenario: Standalone zip next to an unrelated continuation
- **WHEN** the input root contains a standalone `X.zip` and an unrelated `X.z01`
- **THEN** `X.zip` SHALL be extracted as a single container
- **AND** `X.z01` SHALL NOT be deleted

### Requirement: Bound and pre-filter the combination search
Before invoking 7-Zip on a combination of 7z or generic numbered split volumes (`.7z.NNN`, `.<ext>.NNN`), the system SHALL reject it without invoking 7-Zip when the volume sizes are inconsistent:

- every volume except the last SHALL have the same size, and the last SHALL be no larger;
- for a `.7z.001` primary, the sum of the volume sizes SHALL equal the archive size recorded in the 7z start header.

For RAR, ZIP, ZIPX and ARJ volumes, size consistency SHALL only affect the order in which combinations are tried. It SHALL NOT reject a combination.

The system SHALL make at most `MAX_ASSEMBLY_ATTEMPTS` (a fixed constant of 64, not configurable from the CLI) 7-Zip probes per set over the whole run. When the limit is reached, the set SHALL be unresolved with reason "too many combinations".

#### Scenario: Size mismatch rejected without 7-Zip
- **WHEN** a combination has `X.7z.001` of 100 MB and `X.7z.002` of 100 MB, but the start header of `X.7z.001` records 150 MB in total
- **THEN** the combination SHALL be rejected without running 7-Zip

#### Scenario: RAR volumes of different sizes are still tried
- **WHEN** a RAR combination has volumes of different non-final sizes
- **THEN** the combination SHALL still be probed

#### Scenario: Attempt cap reached
- **WHEN** `MAX_ASSEMBLY_ATTEMPTS` probes have failed for a set
- **THEN** no further combination SHALL be tried
- **AND** the set SHALL be unresolved with reason "too many combinations"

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

### Requirement: Treat identical duplicate volumes as consumed
After a set extracts successfully, a leftover volume with the same key and index as one of the consumed volumes SHALL be marked consumed, with reason "duplicate", when its size and content hash both equal that consumed volume's. Content hashes SHALL be computed only for volumes whose sizes already match.

#### Scenario: Reposted duplicate part
- **WHEN** containers `A.7z` and `B.7z` both yield a byte-identical `X.7z.002`
- **AND** the set `X` extracts successfully using the copy from `A.7z`
- **THEN** the copy from `B.7z` SHALL be marked consumed as a duplicate
- **AND** it SHALL NOT cause `B.7z` to be kept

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

### Requirement: Limit lineage depth
The system SHALL NOT open an item whose extraction depth exceeds `max_depth` (default 10). Such an item SHALL become unresolved with reason "max depth".

#### Scenario: Deeply nested archive
- **WHEN** an archive is found at depth 11 with `max_depth` 10
- **THEN** it SHALL NOT be opened
- **AND** it SHALL be preserved to the output folder as unresolved

### Requirement: Clean up consumed derived archives immediately
The system SHALL clean up a derived container or derived multipart volume as soon as it is consumed, honoring the user's deletion mode. It SHALL NOT wait for the end of the run to do so.

#### Scenario: Intermediate container after opening
- **WHEN** derived container `<work>/A/B.zip` is opened successfully
- **THEN** `B.zip` SHALL be removed before the next round starts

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

### Requirement: Save a typed password as soon as it works
A password the user typed at a prompt SHALL be saved as soon as it opens an archive or a set, not at the end of the run. It SHALL be saved to the global book unless the caller chose the input root's folder book (see `password-books`).

#### Scenario: Run interrupted after a password was typed
- **WHEN** the user types a password that opens `A.7z`
- **AND** the run is interrupted while extracting `B.7z`
- **THEN** the password SHALL already be in `passwords.txt`
