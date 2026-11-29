from deepunzip.modules.rename_history import HISTORY_FILENAME

OUTPUT_FOLDER = "unzipped"

# Run work directory created inside each input root by the work pool
# 工作池在每个输入根目录中创建的运行工作目录
WORK_DIR_PREFIX = "temp.deepunzip-"

# Files to ignore when scanning directories
# 扫描目录时忽略的文件
IGNORED_FILES = {
    ".DS_Store",
    "thumbs.db",
    "desktop.ini",
    "passwords.txt",
    # Kept before a book in a legacy code page is first rewritten as UTF-8.
    "passwords.txt.bak",
    # Left behind only when a save is interrupted before it replaces the book.
    "passwords.txt.tmp",
    # The user's uncloaking rules, when the program folder is an input root.
    "cloaked_file_rules.json",
    # Left behind only when saving the rules is interrupted.
    "cloaked_file_rules.json.tmp",
    HISTORY_FILENAME,
    # The settings of the graphical program (`gui/settings_store.py`), when
    # the program folder is an input root.
    "deepunzip-gui-settings.json",
    # Left behind only when saving the settings is interrupted.
    "deepunzip-gui-settings.json.tmp",
}

# A save stages its file as `.deepunzip-staging-<random>.tmp` beside the
# file it replaces (`utils.write_text_atomic`), left behind only when a save
# is interrupted. Saves of earlier versions staged `<name>.<random>.tmp` for
# these names; such leftovers are skipped too.
STAGING_PREFIX = ".deepunzip-staging-"
_STAGED_FILES = (
    "passwords.txt",
    "cloaked_file_rules.json",
    "deepunzip-gui-settings.json",
)


# The lock file beside a password book, `<prefix><book name>`, that every
# save of the book holds for its read, merge and replace
# (`PasswordBook._BookLock`). It is never removed.
LOCK_PREFIX = ".deepunzip-lock-"

# The marker `<prefix><name>` beside an output file whose name is reserved
# by an empty placeholder until the file replaces it (`work_pool._publish`,
# where hard links are not possible). It is removed after the replace.
RESERVING_PREFIX = ".deepunzip-reserving-"


def is_ignored_file(name: str) -> bool:
    """Whether a scan skips a file of this name (`IGNORED_FILES`, staging
    files, the lock files of password books, reservation markers)."""
    if name in IGNORED_FILES or name.startswith((LOCK_PREFIX, RESERVING_PREFIX)):
        return True
    if not name.endswith(".tmp"):
        return False
    return name.startswith(STAGING_PREFIX) or any(
        name.startswith(staged + ".") for staged in _STAGED_FILES
    )


# Multi-part archive patterns for detecting split archives
# 多部分档案模式，用于检测分割档案
MULTI_PART_PATTERNS = [
    r"\.7z\.\d+$",  # .7z.001, .7z.002, etc.
    r"\.rar\.part\d+$",  # .rar.part1, .rar.part2, etc.
    r"\.zip\.\d+$",  # .zip.001, .zip.002, etc.
    r"\.tar\.gz\.\d+$",  # .tar.gz.001, etc.
    r"\.tar\.bz2\.\d+$",  # .tar.bz2.001, etc.
    r"\.tar\.xz\.\d+$",  # .tar.xz.001, etc.
    r"\.part\d+\.rar$",  # .part1.rar, .part2.rar (standard RAR multi-volume)
    r"\.r\d{2}$",  # .r00, .r01 (legacy RAR continuation parts)
    r"\.z\d{2}$",  # .z01, .z02 (spanned ZIP continuation parts)
    r"\.\w+\.part\d+$",  # generic .ext.part1 format
]

# Common filesystem/path error keywords from 7z outputs to detect path-related failures
# 7z输出中常见的文件系统/路径错误关键词，用于检测路径相关故障
PATH_ERROR_KEYWORDS = [
    "cannot create folder",
    "cannot open output file",
    "the system cannot find the path specified",
    "path",
    "file name",
    "directory",
    "cannot create",
    "access denied",
    "permission",
    "disk full",
    "not enough space",
]
