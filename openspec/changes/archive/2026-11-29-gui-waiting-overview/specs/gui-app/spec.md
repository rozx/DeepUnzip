## ADDED Requirements

### Requirement: Overview of a waiting entry
For a waiting entry the window SHALL show what its folder holds and what will happen when it runs. What the folder holds SHALL be read the way the run would scan it, away from the interface thread and without changing any file: how many archives there are (a multipart set counting once), how many of them are multipart sets, their total size, how many file names look disguised, how many other files there are, and the largest archives with their size. What will happen SHALL say how many passwords will be tried, the global ones and the folder's own, or that a locked archive will ask for a password when there is none, and whether extracted originals go to the recycle bin or are deleted permanently. Until the folder has been read the overview SHALL say that it is looking.

#### Scenario: A folder with archives
- **GIVEN** `D:\Downloads` holds `photos.7z`, `movie.part1.rar`, `movie.part2.rar` and `readme.txt`
- **WHEN** `D:\Downloads` is waiting in the queue
- **THEN** its overview SHALL show 2 archives, 1 multipart set and 1 other file
- **AND** no file in `D:\Downloads` SHALL be changed

#### Scenario: Passwords
- **GIVEN** the global book holds 2 passwords and `D:\Downloads\passwords.txt` holds 1 more
- **WHEN** `D:\Downloads` is waiting
- **THEN** its overview SHALL say that 3 passwords will be tried, 2 global and 1 of this folder
