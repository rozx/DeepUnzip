# Project Context

## Purpose

DeepUnzip is a robust and intelligent command-line archive extraction utility for Windows x64, macOS Intel/Apple Silicon, and Linux x64/ARM64. It handles complex archive scenarios including password-protected files, multipart archives, nested structures, and cloaked/obfuscated filenames. The tool provides automated extraction with smart features like drag-and-drop support, intelligent password management, and multilingual support (English/Chinese).

Inspired by: https://github.com/TR-Supowe/Complex-Unzip-Tool

## Tech Stack

### Core Technologies
- **Python**: 3.13+ (primary language; one version for the project, CI and every package)
- **Poetry**: Dependency management and packaging
- **Typer**: CLI framework (version ^0.17.3)
- **Rich**: Rich terminal output and progress display (version ^14.1.0)
- **send2trash**: Safe file deletion to recycle bin (version ^1.8.3)
- **7-Zip**: Archive extraction engine (26.03; native assets and licenses under `7z/`, selected by `modules/seven_zip_runtime.py`)
- **PySide6** (Qt for Python, `pyside6-essentials` ^6.12): the toolkit of the optional graphical program. It is in the optional Poetry group `gui`; the console program does not need it and never imports it

### Development Tools
- **pytest**: Testing framework (version ^7.4.0)
- **black**: Code formatter (line-length: 88, target: py312, the newest the pinned black knows)
- **flake8**: Linter (max-line-length: 88, ignores E203, W503)
- **mypy**: Static type checker (python_version: 3.13, strict mode)
- **PyInstaller**: Standalone executable builder (version ^6.15.0)

### Build & Packaging
- **Poetry scripts**: `deepunzip`, `dz`, `deepunzip-gui` (the graphical program; needs the `gui` group), `build`, `bump`, `bump-patch`, `bump-minor`, `bump-major`
- **Custom build scripts**: `scripts/build.py`, `scripts/build.bat`, `scripts/generate_icon.py`
- **Version management**: `bump2version` (version ^1.0.1)

## Project Conventions

### Code Style

**Formatting**:
- Use **black** for code formatting (88 character line length)
- Target Python 3.8+ compatibility for broader deployment
- Follow PEP 8 style guidelines where applicable

**Naming Conventions**:
- **Files**: snake_case (e.g., `archive_utils.py`, `cloaked_file_detector.py`)
- **Classes**: PascalCase (e.g., `ArchiveGroup`, `PasswordBook`, `CloakedFileDetector`)
- **Functions/Variables**: snake_case (e.g., `parse_volume_name`, `is_valid_archive`)
- **Constants**: UPPER_SNAKE_CASE (e.g., in `modules/const.py`)

**Type Hints**:
- Use type hints for all function signatures (mypy strict mode enabled)
- Import from `typing` module as needed
- Return types are mandatory for all functions

**Documentation**:
- Use docstrings for all public functions and classes
- Inline comments for complex logic
- Keep functions small and focused (prefer pure helpers in `modules/`)

### Architecture Patterns

**Module Organization**:
```
deepunzip/
├── __main__.py          # Entry point for poetry run deepunzip
├── main.py              # CLI application (Typer app)
├── classes/             # Domain models and business logic
│   ├── ArchiveExceptions.py  # Custom exception hierarchy
│   ├── ArchiveGroup.py        # Archive grouping logic
│   ├── ArchiveTypes.py        # Archive type definitions
│   └── PasswordBook.py        # Password management
├── modules/             # Utility functions and helpers
│   ├── archive_utils.py       # Core archive operations
│   ├── archive_extension_utils.py  # Archive type detection
│   ├── file_utils.py          # File operations
│   ├── password_util.py       # Password file handling
│   ├── cloaked_file_detector.py  # Filename uncloaking, rule validation
│   ├── cloak_rule_store.py    # Built-in rules and the user rules file
│   ├── const.py               # Constants
│   ├── regex.py               # Regex patterns
│   ├── events.py              # Run events and the event sink
│   ├── i18n.py                # Message catalog (en/zh) and language selection
│   ├── render.py              # Terminal, plain and JSON renderers
│   ├── seven_zip_progress.py  # 7-Zip progress stream parser
│   └── utils.py               # General utilities
├── gui/                 # Optional graphical program (never imported by the CLI)
│   ├── controller.py, queue_model.py, view_model.py, updates.py,
│   │   result_view.py, threads.py   # every decision; no toolkit import
│   ├── app.py                 # `deepunzip-gui`: start, language, arguments
│   ├── bridge.py              # worker thread -> interface thread (queued Qt signal)
│   ├── theme.py               # the one dark theme: constants and style sheet
│   └── views/                 # PySide6 widgets: window, rail, Tasks page, dialogs
└── config/              # Configuration files
    └── cloaked_file_rules.json  # Built-in cloaked file detection rules
```

**Graphical program (optional)**:
- **Two layers.** The controller layer holds every decision and imports no toolkit, so it is tested without a display. The toolkit layer (`app.py`, `bridge.py`, `theme.py`, `views/`) only renders the view model and forwards what the user does. A rule that seems to be needed in a view belongs in the controller.
- **Thread rule.** The interface thread calls the controller and alone changes the view model. The engine runs on one worker thread, one `extract_files` call per queue entry; each engine event is copied into a frozen update on the worker and crosses to the interface thread through a queued Qt signal (`bridge.QtThreads`), where progress updates are merged. A prompt blocks the worker until the interface thread answers.
- **Same engine, no behaviour of its own.** It extracts through `main.extract_files` like the command line and makes no network request.
- **Text.** Every label is a `gui.` key of the message catalog; the language is set once before the first view is built, and no module of the package calls `t()` at import time.
- Details: `AGENTS.md`, sections "Graphical program: controller and queue" and "Graphical program: toolkit layer".

**Design Principles**:
- **Separation of Concerns**: Domain logic in `classes/`, utilities in `modules/`
- **Single Responsibility**: Each module has a clear, focused purpose
- **Error Handling**: Raise domain exceptions from `classes/ArchiveExceptions.py`
- **Path Handling**: Prefer `pathlib.Path` over string paths
- **Configuration-Driven**: Cloaked file rules are JSON: built-in rules in `config/`, replaced by a user rules file in the program folder when it is valid
- **Dependency Injection**: Pass dependencies as callables (e.g. the work pool's engine, prompt, uncloaker and remover)

**Key Patterns**:
- **Archive Operations**: Centralized in `archive_utils.py` and `archive_extension_utils.py`
- **File Operations**: Use utilities in `file_utils.py` for consistency
- **Password Management**: Multi-source discovery (target dir + tool root)
- **Cloaked File Detection**: Rule-based system with priority ordering
- **Multipart Handling**: Primary vs continuation part identification
- **Nested Extraction**: Recursive extraction with continuation part relocation

### Testing Strategy

**Test Structure**:
```
tests/
├── test_archive_utils.py      # Archive operation tests
├── test_cloaked_file_detector.py  # Cloaked file detection tests
├── test_file_utils.py         # File utility tests
└── test_main.py               # CLI integration tests
```

**Testing Guidelines**:
- Use **pytest** for all tests
- Test files named `test_*.py`
- Cover happy path and at least one edge case per feature
- Prefer small, deterministic test fixtures
- Test error cases (missing password, invalid archive, cloaked files)

**Test Execution**:
```bash
# Run all tests
poetry run pytest -q

# Run specific test file
poetry run pytest tests/test_archive_utils.py -q

# Run with verbose output
poetry run pytest -v
```

**Quality Gates**:
- All tests must pass before committing
- New behavior must be covered by tests
- Regression tests for bug fixes

### Git Workflow

**Branching Strategy**:
- `main` / `master`: Production-ready code
- `feature/*`: Feature development
- `bugfix/*`: Bug fixes
- `hotfix/*`: Critical production fixes

**Commit Conventions**:
- Use concise, descriptive commit messages
- Format: `[type] brief description`
- Types: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`
- Include checklist status in PR descriptions

**Pull Request Template**:
```markdown
- Summary: what changed and why
- Tests: added/updated tests and results (pytest -q passes)
- Impact: user-facing behavior changes? update README.md
- Risks: edge cases considered; rollback plan if needed
```

**Change Workflow**:
1. Branch and plan minimal change set
2. Add/adjust tests (write failing test first if practical)
3. Implement changes (keep diffs small and focused)
4. Run quality gates: build, tests, lint/typecheck
5. Update docs if user-facing behavior changes
6. Commit with clear message and open PR

## Domain Context

### Archive Types Supported

**Primary Formats**:
- ZIP (including spanned multipart: .zip, .z01, .z02, ...)
- RAR (including multipart: .rar, .r00, .r01, ..., .part1.rar, .part2.rar)
- 7z (including multipart: .7z, .7z.001, .7z.002, ...)
- TAR (including compressed: .tar, .tar.gz, .tar.bz2, .tar.xz)
- GZIP, BZIP2, XZ, ARJ, CAB, LZH, LHA, ACE, ISO, IMG, BIN

**Multipart Archive Patterns**:
- 7z volumes: `.7z.001` (primary), `.7z.002+` (continuation)
- TAR multipart: `.tar.gz/.tar.bz2/.tar.xz.001` (primary), `.002+` (continuation)
- RAR volumes: `.rar` or `.part1.rar` (primary), `.r00`, `.r01`, ... (continuation)
- ZIP spanned: `.zip` (primary), `.z01`, `.z02`, ... (continuation)

### Cloaked File Detection

**Purpose**: Detect and normalize disguised archive filenames

**Safety Guards** (never rename these):
- Files already with proper multipart format (`.7z.001`, `.r00`, `.z01`, etc.)
- Files ending with proper single archive extension (`.7z`, `.rar`, `.zip`, etc.)

**Rule Schema**:
```json
{
  "name": "rule-identifier",
  "matching_type": "both|filename|ext",
  "filename_pattern": "regex-pattern",
  "ext_pattern": "regex-pattern",
  "priority": 100,
  "type": "7z|rar|zip|auto",
  "enabled": true
}
```

**Examples**:
- `11111.7z删除` → `11111.7z`
- `11111.7z.00删1` → `11111.7z.001`
- `archive.zip.z0隐藏1` → `archive.zip.z01`
- `file.rar.r00删除` → `file.rar.r00`

### Password Management

**Scopes and try order** (per input root):
1. Global book: `passwords.txt` in the program folder (repository root in source runs), tried on every input root
2. Folder book: `passwords.txt` in the input root's folder, tried on that root only

One view per input root (`PasswordBooks.for_root`); another root's folder book is never used.

**File Format**:
- One password per line
- Blank lines ignored
- Encoding support: `utf-8-sig`, `utf-8`, `gbk`, `gb2312`, `big5`, `utf-16`, `utf-16-le`, `utf-16-be`
- BOM handling: Stripped automatically
- Saving: both books can be written; a save merges with the file on disk and writes UTF-8 in one step; a typed password goes to the global book unless the caller chooses the folder book

### Nested Archive Handling

**Behavior** (work pool, one per input root):
- Every file, scanned or extracted at any depth, is uncloaked, classified and grouped the same way
- Containers are opened one level per round; multipart sets are assembled across containers by widening scope up to the input root
- Unresolved items are always preserved to the output; sources are deleted by lineage at the end
- Non-archive files (e.g., .mp4) are not flagged as corrupted

**Key Functions**:
- `work_pool.WorkPool.run()` - Round-based extraction of one input root
- `multipart_assembly.iter_combinations()` / `prefilter()` - Multipart combination search
- `pool_engine.SevenZipEngine` - 7-Zip classify / extract / probe with the password book
- `is_valid_archive()` - Archive validation with 7-Zip

## Important Constraints

### Technical Constraints
- **Platform**: Windows x64, macOS Intel/Apple Silicon, Linux x64/ARM64
- **Python Version**: 3.13+ required for development
- **Shell**: PowerShell on Windows; bash/zsh on macOS/Linux
- **File System**: Use host-native paths via pathlib/os.path
- **Encoding**: Multiple encoding support for password files (Chinese character support)

### Business Constraints
- **No Network Calls**: Do not exfiltrate secrets or make network calls unless explicitly required
- **Local Execution**: Offline execution on supported platforms
- **Backward Compatibility**: Preserve existing behavior unless intentionally modified
- **Stability**: Keep the app stable and easy to maintain
- **Minimal Changes**: Prefer minimal, well-scoped changes with tests

### Regulatory/Security Constraints
- **No Secret Leakage**: Build scripts must not leak secrets
- **Safe File Deletion**: Default behavior moves files to Recycle Bin, not permanent deletion
- **Password Security**: Passwords stored in plain text files (user's responsibility)
- **7-Zip License**: Must include 7-Zip license in standalone executable

### Development Constraints
- **PR Size**: Keep PRs atomic and under ~300 lines when possible
- **Dependencies**: Avoid introducing new dependencies unless clearly justified
- **Bundled Binaries**: Upgrade only when explicitly requested; preserve upstream bytes, platform licenses, and provenance in `7z/manifest.json`
- **Public APIs**: Keep public APIs stable unless change is intentional and documented

## External Dependencies

### Runtime Dependencies
- **7-Zip**: Native bundled engine for the host platform (required for archive operations)
  - Locations: `7z/windows-x64/7z.exe` + `7z.dll`, `7z/macos/7zz`, `7z/linux-x64/7zzs`, `7z/linux-arm64/7zzs`
  - License: Must include the `License.txt` next to the selected engine in distribution
  - Version: 26.03 (managed separately from Python dependencies)

### Python Dependencies (via Poetry)
- **typer** (^0.17.3): CLI framework for command-line interface
- **rich** (^14.1.0): Rich terminal output and progress bars
- **send2trash** (^1.8.3): Safe file deletion to Recycle Bin

### Optional Dependencies (Poetry group `gui`)
- **pyside6-essentials** (^6.12): Qt for Python, for the graphical program only. Install with `poetry install --with gui`. It could not run below Python 3.12 (on 3.11 its Linux packages lose references to `True` and `None` and the interpreter dies); the project uses 3.13. Its wheels need macOS 14 or later, glibc 2.34 on Linux x64 and glibc 2.39 on Linux ARM64; these limits apply to the graphical program, not to the console program

### Development Dependencies
- **pytest** (^7.4.0): Testing framework
- **black** (^23.7.0): Code formatter
- **flake8** (^6.0.0): Linter
- **mypy** (^1.5.0): Static type checker
- **PyInstaller** (^6.15.0): Standalone executable builder
- **bump2version** (^1.0.1): Version management

### Build Tools
- **Poetry**: Dependency management and packaging
- **Python**: 3.13+ interpreter
- **PowerShell**: Default shell for Windows development

### No External Services
- **No APIs**: No external API calls
- **No Databases**: No database dependencies
- **No Cloud Services**: No cloud service integrations
- **Offline Capable**: Fully functional offline

### Configuration Files
- **pyproject.toml**: Poetry configuration and tool settings
- **poetry.lock**: Locked dependency versions
- **.flake8**: Flake8 configuration
- **.bumpversion.cfg**: Bump2version configuration
- **cloaked_file_rules.json**: Built-in cloaked file detection rules (in `deepunzip/config/`, read-only, bundled into a release package)
- **cloaked_file_rules.json** (program folder): the user's rule list; replaces the built-in rules when valid, otherwise the run warns and uses the built-ins

### Entry Points
- **CLI Entry**: `deepunzip/__main__.py` and `deepunzip/main.py`
- **Graphical Entry**: `deepunzip/gui/app.py` (`main`); without PySide6 it prints one line naming the `gui` group and exits with code 2
- **Poetry Scripts**: `deepunzip`, `dz`, `deepunzip-gui`, `build`, `bump`, `bump-patch`, `bump-minor`, `bump-major`
- **Standalone Executable**: `dist/deepunzip.exe` on Windows; `dist/deepunzip` on macOS/Linux (build on the target OS/architecture)

### Testing Infrastructure
- **Test Runner**: pytest
- **Test Location**: `tests/` directory
- **Test Coverage**: Archive operations, cloaked file detection, file utilities, CLI integration
- **Graphical program**: the controller layer is tested without a toolkit (`tests/test_gui_*.py` on `InlineThreads`); the bridge and the window are tested on Qt's offscreen platform (`tests/test_gui_bridge.py`, `tests/test_gui_window.py`, `tests/qt_support.py`) and are skipped when PySide6 is not installed. CI installs the `gui` group on the Ubuntu runner only

### Documentation
- **README.md**: User-facing documentation in Simplified Chinese, with translations `README.en.md`, `README.zh-TW.md`, `README.ja.md` and `README.ko.md` in the same structure; their screenshots (`docs/images/`) come from `scripts/generate_screenshots.py`
- **AGENTS.md**: AI agent guidelines and project conventions
- **Release Notes**: `docs/releaseNotes/vX.Y.Z.md`, bilingual, written by the `release-ready` skill (`.claude/skills/release-ready/`) on the `release/vX.Y.Z` branch
- **OpenSpec**: `openspec/` directory for spec-driven development

## Quick Reference

### Common Commands
```powershell
# Run the tool
poetry run deepunzip "C:\path\to\archives"

# Run tests
poetry run pytest -q

# Build standalone executable
poetry run build

# Format code
poetry run black deepunzip/ tests/

# Lint code
poetry run flake8 deepunzip/ tests/

# Type check
poetry run mypy deepunzip/

# Graphical program (optional dependency group)
poetry install --with gui
poetry run deepunzip-gui
poetry run build --gui
```

### Key File Locations
- **7-Zip Binary**: See `7z/README.md` for the native platform paths
- **Built-in uncloaking rules**: `deepunzip/config/cloaked_file_rules.json`
- **User uncloaking rules**: `cloaked_file_rules.json` in the program folder, through `deepunzip/modules/cloak_rule_store.py`
- **CLI Entry**: `deepunzip/__main__.py`
- **Main Logic**: `deepunzip/main.py`
- **Graphical program**: `deepunzip/gui/` (entry `deepunzip/gui/app.py`)
- **Core Modules**: `deepunzip/modules/`
- **Domain Classes**: `deepunzip/classes/`
- **Tests**: `tests/`

### Quality Gates Checklist
- [ ] CLI `--help` works without errors
- [ ] All tests pass (`poetry run pytest -q`)
- [ ] No syntax/type errors
- [ ] No unnecessary refactors
- [ ] Docs updated if behavior changed
- [ ] Linting passes (`flake8`)
- [ ] Type checking passes (`mypy`)
- [ ] Formatting applied (`black`)
