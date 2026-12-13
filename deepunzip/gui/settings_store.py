"""
The settings file of the graphical program, in the program folder.
图形界面程序的设置文件，位于程序文件夹。

`deepunzip-gui-settings.json`, next to `passwords.txt` and the user rules
file:

    {"version": 1, "language": "system", "permanent_delete": false}

`language` is "system" or one of `i18n.LANGUAGES`. A missing file, a file
that is not a JSON object, or an unknown value for a key gives the default
for what is affected; reading never raises and never writes. A save keeps
the keys this version does not know. Only the graphical program reads this
file: the console program never imports this module.
See openspec/changes/archive/2026-11-29-add-gui-settings/design.md (D1).
"""

import json
import os
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Optional

from deepunzip.modules import program_folder
from deepunzip.modules.i18n import LANGUAGES
from deepunzip.modules.utils import write_text_atomic

# Also in `const.IGNORED_FILES`, which must not import this package.
FILE_NAME = "deepunzip-gui-settings.json"
VERSION = 1

# The language choice "follow the system".
SYSTEM = "system"
LANGUAGE_CHOICES = (SYSTEM, *LANGUAGES)


@dataclass(frozen=True)
class Settings:
    """The choices, with their defaults."""

    language: str = SYSTEM
    permanent_delete: bool = False
    # Where extracted files go by default: None, into each input folder
    # (`unzipped`); else this folder, one folder per input folder in it.
    output_folder: Optional[str] = None
    # Start extracting automatically when files are opened from the OS.
    auto_extract_on_open: bool = False
    # Close the window automatically after a launched quick-open finishes
    # cleanly with no unresolved items, failures, cancellations or waiting entries.
    auto_close_after_extract: bool = False
    # Saved prior OS handlers so unsetting default archiver restores them.
    previous_default_handlers: tuple[tuple[str, str], ...] = ()


class SettingsStore:
    """Reads and writes the settings file."""

    def __init__(self, path: Optional[str] = None) -> None:
        """`path` is for tests; the file is in the program folder."""
        self._path = path

    @property
    def path(self) -> str:
        if self._path is not None:
            return self._path
        return str(program_folder.program_folder() / FILE_NAME)

    def load(self) -> Settings:
        """The saved choices; the default for each one that is not there
        or has a value this version does not know."""
        stored = self._read()
        defaults = Settings()
        language = stored.get("language")
        permanent = stored.get("permanent_delete")
        output = stored.get("output_folder")
        auto_extract = stored.get("auto_extract_on_open")
        auto_close = stored.get("auto_close_after_extract")
        raw_handlers = stored.get("previous_default_handlers")
        handlers: tuple[tuple[str, str], ...] = ()
        if isinstance(raw_handlers, dict):
            handlers = tuple(
                sorted(
                    (k, v)
                    for k, v in raw_handlers.items()
                    if isinstance(k, str) and k and isinstance(v, str) and v
                )
            )
        return Settings(
            language=(
                language
                if isinstance(language, str) and language in LANGUAGE_CHOICES
                else defaults.language
            ),
            # Only a real `true`: nothing else may make deletion permanent.
            permanent_delete=(
                permanent if isinstance(permanent, bool) else defaults.permanent_delete
            ),
            # Only an absolute path: anything else extracts into each folder.
            output_folder=(
                output
                if isinstance(output, str) and output and os.path.isabs(output)
                else defaults.output_folder
            ),
            auto_extract_on_open=(
                auto_extract
                if isinstance(auto_extract, bool)
                else defaults.auto_extract_on_open
            ),
            auto_close_after_extract=(
                auto_close
                if isinstance(auto_close, bool)
                else defaults.auto_close_after_extract
            ),
            previous_default_handlers=handlers,
        )

    def save(self, settings: Settings) -> None:
        """Write the choices, keeping what else is in the file now.

        Raises OSError when the file cannot be written; the file is then as
        it was.
        """
        stored = self._read()
        stored["version"] = VERSION
        stored["language"] = settings.language
        stored["permanent_delete"] = settings.permanent_delete
        stored["output_folder"] = settings.output_folder
        stored["auto_extract_on_open"] = settings.auto_extract_on_open
        stored["auto_close_after_extract"] = settings.auto_close_after_extract
        if settings.previous_default_handlers:
            stored["previous_default_handlers"] = dict(
                settings.previous_default_handlers
            )
        else:
            stored.pop("previous_default_handlers", None)
        text = json.dumps(stored, ensure_ascii=False, indent=2) + "\n"
        # The first save creates the folder of the user's files.
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(self.path, text)

    def _read(self) -> dict[str, Any]:
        """The file as it is now; empty when it is not a JSON object."""
        try:
            with open(self.path, encoding="utf-8-sig") as handle:
                stored = json.load(handle)
        except (OSError, ValueError, RecursionError):
            return {}
        return stored if isinstance(stored, dict) else {}
