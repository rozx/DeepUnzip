## Context

`file_utils.read_dir` returns the files a run of some paths would scan: it skips `unzipped/`, the chosen output folder, run work directories and the program's own installation. `CloakedFileDetector.explain` says what the detector would rename a file to and changes nothing. `multipart_assembly.parse_volume_name` and `archive_extension_utils.detect_archive_info` read only names. `rule_editor.Background` runs a job away from the interface thread (`bridge.QtBackground` in the window).

## Goals / Non-Goals

**Goals:**
- An overview that says what Start would work on, before Start, without touching a file.

**Non-Goals:**
- Asking 7-Zip: the overview judges by name (after the predicted uncloaking), as the queue's first look; 7-Zip decides during the run.

## Decisions

### D1. The run's own view of the folder
The overview uses `read_dir` with the entry's paths and output folder, and the active rules' detector, so it counts what the run would scan. A file is an archive when its name, after the predicted uncloaking, is a volume name or an archive name; volumes of one base and family in one folder are one set; a single `.rar` or `.zip` without continuation is an archive.

### D2. In the background, once per entry and paths
`Overviews` reads an entry's folder once for each combination of its paths and output folder, through `Background`, and tells the page when the result is there. At most 20000 files are looked at; the overview says when there were more.

### D3. The plan comes from the same places the run uses
The password count is the root's list as the engine builds it (global first, then the folder's passwords that are not global); the treatment of originals is the deletion mode an entry that starts now would get.
