# multipart-format-detection Specification

## Purpose
Recognize every supported multi-volume naming scheme, grouping each set by format family and entering it only through its primary volume, without misgrouping or deleting ordinary numbered files.

## Requirements

### Requirement: Recognize 7-Zip generic numbered volume splits for any base extension

The tool MUST recognize files named `name.{ext}.NNN` (a zero-padded numeric suffix of 3 or more digits) as one 7-Zip generic volume split, for any base extension `{ext}` (e.g. `zip`, `rar`, `iso`, `bin`). `parse_volume_name` MUST give all parts of the set the same volume key, and the `.001` part (the lowest numbered volume) MUST be the only primary, regardless of the order the files are seen. The existing behavior for `name.7z.NNN` and `name.tar.{gz,bz2,xz}.NNN` MUST be preserved unchanged.

#### Scenario: Split ZIP volumes group with the .001 as primary
- **WHEN** `parse_volume_name` parses `a.zip.001` and `a.zip.002`
- **THEN** both have the same key, and only `a.zip.001` is primary

#### Scenario: Split RAR volumes group with the .001 as primary
- **WHEN** `parse_volume_name` parses `a.rar.001` and `a.rar.002`
- **THEN** both have the same key, and only `a.rar.001` is primary

#### Scenario: Split ISO (arbitrary extension) volumes group with the .001 as primary
- **WHEN** `parse_volume_name` parses `a.iso.001` and `a.iso.002`
- **THEN** both have the same key, and only `a.iso.001` is primary

#### Scenario: Existing 7z and tar split parsing is preserved
- **WHEN** `parse_volume_name` parses `a.7z.001` and `a.tar.gz.001`
- **THEN** `a.7z.001` yields base `a` and family `7z`, and `a.tar.gz.001` yields base `a` and family `tar.gz`

#### Scenario: Primary selection is independent of insertion order
- **WHEN** `a.zip.002` is seen before `a.zip.001`
- **THEN** `a.zip.001` is still the primary of the set

### Requirement: Numbered continuation parts are never entry points or nested archives

A numbered continuation part `name.<ext>.NNN` with `NNN` not equal to 1 MUST NOT
be a primary, MUST NOT be opened as a nested archive during recursive
extraction, and MUST wait in the work pool to join its set or be preserved to
the output like other multipart continuations.

#### Scenario: Continuation discovered during nested extraction is not recursed into
- **WHEN** recursive extraction encounters `name.zip.002` among extracted files
- **THEN** it joins its multipart set or is preserved as an unmatched volume, and is not extracted as a nested archive

#### Scenario: Continuation cannot win primary selection
- **WHEN** `parse_volume_name` parses `a.iso.002`
- **THEN** it is not primary, and its index is 2

### Requirement: Recognize WinZip ZIPX split sets

A set named `name.zipx` plus `name.zx01`, `name.zx02`, … MUST be recognized as a
single multipart set: `parse_volume_name` gives every part the same key,
`name.zipx` is the primary, and the `.zxNN` files are continuations.

#### Scenario: ZIPX split set groups with .zipx as primary
- **WHEN** `parse_volume_name` parses `a.zipx`, `a.zx01` and `a.zx02`
- **THEN** all three have the same key, and only `a.zipx` is primary

### Requirement: Recognize ARJ multi-volume sets

A set named `name.arj` plus `name.a01`, `name.a02`, … MUST be recognized as a
single multipart set: `parse_volume_name` gives every part the same key,
`name.arj` is the primary, and the `.aNN` files are continuations.

#### Scenario: ARJ multi-volume set groups with .arj as primary
- **WHEN** `parse_volume_name` parses `a.arj`, `a.a01` and `a.a02`
- **THEN** all three have the same key, and only `a.arj` is primary

### Requirement: Recognize ACE multi-volume sets (classification only)

A set named `name.ace` plus `name.c00`, `name.c01`, … MUST be recognized as a
single multipart set: `parse_volume_name` gives every part the same key,
`name.ace` is the primary, and the `.cNN` files are continuations. Because the
bundled 7-Zip engine cannot decode ACE, extraction of such a set MUST fail
through the normal failure path and the source parts MUST be retained (no
deletion).

#### Scenario: ACE multi-volume set groups with .ace as primary
- **WHEN** `parse_volume_name` parses `a.ace`, `a.c00` and `a.c01`
- **THEN** all three have the same key, and only `a.ace` is primary

#### Scenario: ACE extraction failure retains source parts
- **WHEN** extraction of an ACE multipart set fails because the engine cannot decode ACE
- **THEN** the source `.ace`/`.cNN` parts remain in place and are not deleted, recycled, or moved away

### Requirement: Distinct archive families sharing a base name are not merged

Files that share a base name and directory but belong to different archive families MUST NOT get the same volume key; only files of the same family (including its continuation parts) form a set.

#### Scenario: A standalone .7z is not merged into a spanned .zip set
- **WHEN** `parse_volume_name` parses `foo.7z`, `foo.zip`, `foo.z01` and `foo.z02`
- **THEN** `foo.7z` is not a volume, and the other three have one key with `foo.zip` as primary

### Requirement: Misclassified numbered non-archives are never deleted

The tool MUST NOT delete, recycle, or move away an ordinary numbered file (e.g. `report.2024.001`) that was classified as a volume but is not actually an archive; source deletion happens only after a successful extraction.

#### Scenario: A non-archive numbered file survives a failed extraction attempt
- **WHEN** a numbered file that is not a valid archive is processed as a multipart primary and extraction fails
- **THEN** the file remains in place and is not deleted, recycled, or moved away
