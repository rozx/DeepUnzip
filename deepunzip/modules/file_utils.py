import os
import re
import shutil
from send2trash import send2trash

from deepunzip.modules.const import (
    is_ignored_file,
    OUTPUT_FOLDER,
    WORK_DIR_PREFIX,
)
from deepunzip.modules import cloak_rule_store, program_folder
from deepunzip.modules.cloaked_file_detector import CloakedFileDetector
from deepunzip.modules.regex import multipart_regex
from deepunzip.modules.i18n import t

_MEANINGLESS_OUTPUT_FOLDER_ALLOWED_CHARS_RE = re.compile(
    r"^[0-9\+\-_\.,\(\)\[\]\{\}!@#\$%\^&=]+$"
)
_DATE_LIKE_FOLDER_RE = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$")


def _is_meaningless_output_folder_name(folder_name: str) -> bool:
    """Return True if folder name is considered meaningless for output layout.

    Intended for flattening leading folders under the output root.
    """

    name = (folder_name or "").strip()
    if not name:
        return False

    # Do not treat dates as meaningless (e.g., 2024-01-01)
    if _DATE_LIKE_FOLDER_RE.match(name):
        return False

    # Must contain at least one digit
    if not any(ch.isdigit() for ch in name):
        return False

    # Must not contain letters or CJK characters
    if re.search(r"[A-Za-z]", name):
        return False
    if re.search(r"[\u4e00-\u9fff]", name):
        return False

    # Only allow digits plus specific symbols
    return bool(_MEANINGLESS_OUTPUT_FOLDER_ALLOWED_CHARS_RE.match(name))


def normalize_output_relative_path(relative_path: str) -> str:
    """Normalize a relative path by stripping meaningless *leading* folders.

    Example:
    - "1/aaa.jpg" -> "aaa.jpg"
    - "1/5555+/222.jpg" -> "222.jpg"

    Only leading directories are stripped; once a meaningful directory is reached,
    the remaining structure is preserved.
    """

    if relative_path in ("", "."):
        return relative_path

    norm = os.path.normpath(relative_path)
    parts = [p for p in norm.split(os.path.sep) if p not in ("", ".")]
    if not parts:
        return relative_path

    filename = parts[-1]
    dir_parts = parts[:-1]

    while dir_parts and _is_meaningless_output_folder_name(dir_parts[0]):
        dir_parts.pop(0)

    if dir_parts:
        return os.path.join(*dir_parts, filename)
    return filename


def _multipart_input_key(filename: str) -> tuple[str, str] | None:
    """Identify an exact volume set without merging different split conventions."""
    if re.search(multipart_regex, filename, re.IGNORECASE):
        numbered = re.match(r"^(.*)\.\d+$", filename)
        if numbered:
            return "numbered", os.path.normcase(numbered.group(1))
    rar_part = re.match(r"^(.*)\.part\d+\.rar$", filename, re.IGNORECASE)
    if rar_part:
        return "rar-part", os.path.normcase(rar_part.group(1))
    # Ambiguous primary names (.zip/.rar/...) only match their own continuations.
    for family, suffix in (
        ("rar", r"rar|r\d{2}"),
        ("zip", r"zip|z\d{2}"),
        ("zipx", r"zipx|zx\d{2}"),
        ("arj", r"arj|a\d{2}"),
        ("ace", r"ace|c\d{2}"),
    ):
        match = re.match(rf"^(.*)\.(?:{suffix})$", filename, re.IGNORECASE)
        if match:
            return family, os.path.normcase(match.group(1))
    return None


class _SameFolder:
    """Tests whether a path is `folder` (or file), by its place on disk, not
    its spelling."""

    def __init__(self, folder: str | None) -> None:
        try:
            self._target = os.stat(folder) if folder else None
        except OSError:
            self._target = None  # it does not exist, so nothing is in it

    def __call__(self, path: str) -> bool:
        if self._target is None:
            return False
        try:
            return os.path.samestat(os.stat(path), self._target)
        except OSError:
            return False


def read_dir(
    file_paths: list[str],
    *,
    output_dir: str | None = None,
    detector: CloakedFileDetector | None = None,
) -> list[str]:
    """Read directory contents 读取目录内容

    `output_dir`, the output folder chosen for the input root, is skipped by
    path wherever it is met, also when it is the folder being walked.

    The program's own installation (`program_folder.installation_paths`: the
    folder of a one-folder package, the app bundle, or a one-file program's
    executable and the folder it unpacked itself into) is skipped in the same
    way, so the program never takes its own files for input.

    `detector` previews disguised names, to find the sibling volumes of a file
    passed as input. A run passes the detector it renames with, so the preview
    and the renames use the same rules; without one the active rules are loaded
    when a preview is first needed.
    """
    result = []
    is_output_dir = _SameFolder(output_dir)
    own_places = [_SameFolder(str(p)) for p in program_folder.installation_paths()]

    def is_installation(candidate: str) -> bool:
        return any(is_own(candidate) for is_own in own_places)

    def multipart_key(path: str) -> tuple[str, str] | None:
        nonlocal detector
        key = _multipart_input_key(os.path.basename(path))
        if key is not None:
            return key
        if detector is None:
            detector = create_cloaked_detector()
        # Preview only. Step 4 owns actual renames and their recovery history.
        normalized = detector.detect_cloaked_file(path)
        return (
            _multipart_input_key(os.path.basename(normalized)) if normalized else None
        )

    # Use ignored files from constants
    for path in file_paths:
        if os.path.isdir(path):
            if is_output_dir(path) or is_installation(path):
                continue
            # Read files from directory
            for root, dirs, files in os.walk(path):
                # Skip the output folder, run work directories and the
                # program's own installation (with contents)
                dirs[:] = [
                    d
                    for d in dirs
                    if d != OUTPUT_FOLDER
                    and not d.startswith(WORK_DIR_PREFIX)
                    and not is_output_dir(os.path.join(root, d))
                    and not is_installation(os.path.join(root, d))
                ]

                for filename in files:
                    file_path = os.path.join(root, filename)
                    if not is_ignored_file(filename) and not is_installation(file_path):
                        result.append(file_path)
        else:
            # Check if the file is ignored
            basename = os.path.basename(path)
            if not is_ignored_file(basename):
                result.append(path)
                key = multipart_key(path) if os.path.isfile(path) else None
                if key is not None and os.path.isfile(path):
                    directory = os.path.dirname(path)
                    try:
                        with os.scandir(directory or ".") as siblings:
                            for sibling in siblings:
                                sibling_path = os.path.join(directory, sibling.name)
                                if (
                                    not is_ignored_file(sibling.name)
                                    and sibling.is_file()
                                    and multipart_key(sibling_path) == key
                                ):
                                    result.append(sibling_path)
                    except OSError:
                        # Discovery is best-effort; keep the explicitly selected file.
                        pass

    # make sure the result is unique
    return list(set(result))


def rename_file(old_path: str, new_path: str, error_callback=None) -> bool:
    """
    Rename a file or directory 重命名文件或目录
    For example, "old_name.txt" to "new_name.txt"
    例如："old_name.txt" 到 "new_name.txt"

    Args:
        old_path: Original path
        new_path: New path
        error_callback: Optional callback function to handle errors

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        os.rename(old_path, new_path)
        return True
    except (OSError, IOError, PermissionError) as e:
        error_msg = t("file.rename_error", old=old_path, new=new_path, error=e)
        if error_callback:
            error_callback(error_msg)
        return False


def safe_remove(
    file_path: str, use_recycle_bin: bool = True, error_callback=None
) -> bool:
    """
    Safely remove a file or folder, optionally moving it to recycle bin instead of
    permanent deletion.
    安全删除文件或文件夹，可选择移动到回收站而不是永久删除。

    Args:
        file_path (str): Path to the file or folder to remove
        use_recycle_bin (bool): If True, move to recycle bin; if False,
            permanently delete
        error_callback: Optional callback function to handle errors

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        if os.path.exists(file_path):
            if use_recycle_bin:
                send2trash(file_path)
                return True
            elif os.path.isdir(file_path):
                shutil.rmtree(file_path)
                return True
            else:
                os.remove(file_path)
                return True
        return False
    except (OSError, IOError, PermissionError, FileNotFoundError) as e:
        error_msg = t("file.remove_error", path=file_path, error=e)
        if error_callback:
            error_callback(error_msg)
        return False


def create_cloaked_detector(
    active: cloak_rule_store.ActiveRules | None = None,
) -> CloakedFileDetector:
    """A detector for the active uncloaking rules: the user rules file when it
    is valid, otherwise the built-in rules (see `cloak_rule_store`).

    A caller that has loaded the active rules passes them, so the user file is
    read once. Nothing is reported here; `main.extract_files` reports a user
    file that is not used.
    """
    return cloak_rule_store.create_detector(active)


def move_files_preserving_structure(
    file_paths: list[str],
    source_root: str,
    destination_root: str,
    verbose: bool = False,
    progress_callback: callable = None,
    success_callback: callable = None,
    error_callback: callable = None,
) -> list[str]:
    """
    Move files from source to destination while preserving directory structure.
    在保持目录结构的同时将文件从源移动到目标

    Args:
        file_paths: List of file paths to move 要移动的文件路径列表
        source_root: Root directory to calculate relative paths from 计算相对路径的根目录
        destination_root: Root directory to move files to 移动文件到的根目录
        verbose: Print verbose output 打印详细输出
        progress_callback: Optional callback function for progress updates 可选的进度更新回调函数
        success_callback: Optional callback function for success messages 可选的成功消息回调函数
        error_callback: Optional callback function for error messages 可选的错误消息回调函数

    Returns:
        List of relative paths that were successfully moved 成功移动的相对路径列表
    """
    moved_files = []

    for file_path in file_paths:
        if os.path.exists(file_path):
            try:
                # Calculate relative path from source root to preserve structure
                relative_path = os.path.relpath(file_path, source_root)
                relative_path = normalize_output_relative_path(relative_path)
                destination = os.path.join(destination_root, relative_path)

                # Create destination directory if it doesn't exist
                destination_dir = os.path.dirname(destination)
                os.makedirs(destination_dir, exist_ok=True)

                # Handle duplicate filenames while preserving directory structure
                counter = 1
                original_destination = destination
                while os.path.exists(destination):
                    name, ext = os.path.splitext(original_destination)
                    destination = f"{name}_{counter}{ext}"
                    counter += 1

                shutil.move(file_path, destination)
                moved_files.append(relative_path)

                # Call progress callback if provided
                if progress_callback:
                    progress_callback()
                if verbose and success_callback:
                    success_callback(t("file.moved", path=relative_path))

            except (OSError, IOError, PermissionError) as e:
                error_msg = t("file.move_error", path=file_path, error=e)
                if error_callback:
                    error_callback(error_msg)

    return moved_files
