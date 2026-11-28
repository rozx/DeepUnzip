## MODIFIED Requirements

### Requirement: DeepUnzip names
The project SHALL use these names:

| What | Name |
| --- | --- |
| Product (English) | DeepUnzip |
| Product (Chinese) | 深度解压 |
| Distribution | `deepunzip` |
| Python package | `deepunzip` |
| CLI commands | `deepunzip`, plus the short alias `dz` |
| Standalone executable | `deepunzip` (`deepunzip.exe` on Windows) |
| Graphical command | `deepunzip-gui` |
| Graphical executable | `deepunzip-gui` (`deepunzip-gui.exe` on Windows, `DeepUnzip.app` on macOS) |
| Environment variable prefix | `DEEPUNZIP_` |

User-facing output, help text and documentation SHALL NOT use the old name, except in historical release notes, archived OpenSpec changes, and the rename notice of the v2.0.0 release notes.

#### Scenario: Version output
- **WHEN** the user runs `deepunzip --version`
- **THEN** the output SHALL name the product DeepUnzip (or 深度解压 in Chinese) and the version

#### Scenario: Short alias
- **WHEN** the user runs `dz <path>` in a Poetry environment
- **THEN** it SHALL behave exactly like `deepunzip <path>`

#### Scenario: Window title
- **WHEN** the graphical program is open
- **THEN** its window title SHALL name the product DeepUnzip (or 深度解压 in Chinese)
