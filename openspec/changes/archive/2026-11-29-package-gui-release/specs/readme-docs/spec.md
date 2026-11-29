## MODIFIED Requirements

### Requirement: Shared README structure
All five README files SHALL contain the same top-level (`##`) sections in the same order:

1. Screenshot
2. What it solves
3. Features
4. Quick start
5. Usage
6. How it works
7. Release packages
8. FAQ
9. Development
10. License and acknowledgment

The Usage section SHALL document `--json`, the exit codes and `DEEPUNZIP_LANG`. The Quick start section SHALL describe starting both the console package and the graphical package. The Release packages section SHALL list the console and the graphical download for every target. The FAQ SHALL state the system requirements of the graphical package. A test SHALL fail when a README file is missing, lacks the switcher, or has a different number of `##` sections than `README.md`.

#### Scenario: Translation drifts
- **WHEN** a section is added to `README.md` but not to `README.ko.md`
- **THEN** the README structure test SHALL fail

#### Scenario: Ten downloads listed
- **WHEN** a reader opens the Release packages section of any README
- **THEN** it SHALL list a console archive and a graphical archive for each of the five targets
