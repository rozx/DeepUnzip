"""
7-Zip engine for the work pool.
工作池使用的 7-Zip 引擎。

Implements `work_pool.Engine` on top of the existing 7-Zip helpers: archive
classification, one-level extraction and header-only probes, each trying the
empty password first and then the password book in order. Outcomes carry the
password's position in the book (password #N) so output never shows it.
With an event sink, extraction reports 7-Zip's percentage as Progress events.
"""

import os
import shutil
from typing import Any, Callable, Optional, Protocol

from deepunzip.classes.ArchiveTypes import (
    ArchiveCorruptedError,
    ArchiveError,
    ArchiveMissingVolumeError,
    ArchiveNotFoundError,
    ArchiveParsingError,
    ArchivePasswordError,
    ArchiveUnsupportedError,
    SevenZipNotFoundError,
)
from deepunzip.modules import archive_utils
from deepunzip.modules import multipart_assembly as ma
from deepunzip.modules.const import PATH_ERROR_KEYWORDS
from deepunzip.modules.events import Event, Progress
from deepunzip.modules.run_control import RunControl
from deepunzip.modules.work_pool import Outcome, PasswordRef


class PasswordSource(Protocol):
    def get_passwords(self) -> list[str]:
        ...

    def add_password(self, password: str) -> None:
        ...


def _reset_dir(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)


def _archive_bytes(archive: str) -> Optional[int]:
    """Size of the archive plus its sibling volumes (an assembly folder is one set)."""
    try:
        volume = ma.parse_volume_name(archive)
        if volume is None:
            return os.path.getsize(archive)
        folder = os.path.dirname(archive)
        total = 0
        for name in os.listdir(folder):
            sibling = ma.parse_volume_name(name)
            if sibling is not None and sibling.key == volume.key:
                total += os.path.getsize(os.path.join(folder, name))
        return total
    except OSError:
        return None


class SevenZipEngine:
    """Work-pool engine backed by the bundled 7-Zip."""

    def __init__(
        self,
        book: PasswordSource,
        seven_zip_path: Optional[str] = None,
        emit: Optional[Callable[[Event], None]] = None,
        on_learn: Optional[Callable[[], None]] = None,
        save_destination: Optional[Callable[[], str]] = None,
        control: Optional[RunControl] = None,
    ) -> None:
        self.book = book
        self.seven_zip_path = seven_zip_path
        self.emit = emit
        # Called once a typed password that worked is in the book (to save it).
        self.on_learn = on_learn
        # Says where a typed password goes: "global" (the default) or "folder".
        self.save_destination = save_destination
        # With a control every 7-Zip call can be stopped: a cancel raises
        # ExtractionCancelled, which no handler below catches (it is not an
        # Exception), so it is never an outcome or a reason to try the next
        # password. Without one the helpers are called exactly as before.
        self._control: dict[str, Any] = {} if control is None else {"control": control}

    # ---------- helpers ----------

    def _progress(
        self, archive: str, total: Optional[int]
    ) -> Optional[Callable[[int], None]]:
        """A callback turning 7-Zip percentages into Progress events, or None."""
        emit = self.emit
        if emit is None:
            return None
        last: list[int] = []

        def report(percent: int) -> None:
            if last and last[0] == percent:
                return
            last[:] = [percent]
            done = total * percent // 100 if total is not None else None
            emit(Progress(archive, percent, done, total))

        return report

    def _snapshot(self) -> list[str]:
        """The book as it is now. One attempt takes its candidates and the
        number of the password that worked from the same snapshot, so an edit
        made meanwhile cannot change what is reported."""
        return self.book.get_passwords()

    @staticmethod
    def _candidates(password: Optional[str], book: list[str]) -> list[str]:
        if password is not None:
            return [password]
        return ["", *(p for p in book if p)]

    @staticmethod
    def _ref(password: str, book: list[str]) -> PasswordRef:
        if password == "":
            return 0
        if password in book:
            return book.index(password) + 1
        return "entered"

    # ---------- Engine ----------

    def classify(self, path: str) -> str:
        if archive_utils.is_valid_archive(
            path, password="", seven_zip_path=self.seven_zip_path, **self._control
        ):
            return "container"
        if archive_utils._has_zip_document_extension(
            path
        ) and archive_utils._is_intact_zip_document(
            path, password="", seven_zip_path=self.seven_zip_path, **self._control
        ):
            return "regular"
        if archive_utils.detect_archive_extension(path) is None:
            return "regular"
        return "broken"

    def extract(
        self, archive: str, dest: str, password: Optional[str] = None
    ) -> Outcome:
        saw_password = False
        # Sized once: every password attempt extracts the same volumes.
        total = _archive_bytes(archive) if self.emit is not None else None
        book = self._snapshot()
        for candidate in self._candidates(password, book):
            _reset_dir(dest)
            try:
                extracted = archive_utils.extractArchiveWith7z(
                    archive_path=archive,
                    output_path=dest,
                    password=candidate,
                    seven_zip_path=self.seven_zip_path,
                    overwrite=True,
                    on_progress=self._progress(archive, total),
                    **self._control,
                )
            except ArchivePasswordError:
                saw_password = True
                continue
            except ArchiveMissingVolumeError as error:
                return Outcome("missing_volume", detail=str(error))
            except ArchiveUnsupportedError as error:
                return Outcome("unsupported", detail=str(error))
            except (ArchiveCorruptedError, ArchiveNotFoundError) as error:
                return Outcome("failed", detail=str(error))
            except SevenZipNotFoundError:
                raise
            except ArchiveError as error:
                if any(key in str(error).lower() for key in PATH_ERROR_KEYWORDS):
                    return Outcome("failed", detail=str(error))
                continue
            if extracted:
                return Outcome("ok", candidate, self._ref(candidate, book))
        _reset_dir(dest)
        return Outcome("password" if saw_password else "failed")

    def probe(self, archive: str, password: Optional[str] = None) -> Outcome:
        saw_password = False
        book = self._snapshot()
        for candidate in self._candidates(password, book):
            try:
                archive_type, _content, volumes = archive_utils._list_archive_with7z(
                    archive,
                    password=candidate,
                    seven_zip_path=self.seven_zip_path,
                    **self._control,
                )
            except ArchivePasswordError:
                saw_password = True
                continue
            except ArchiveMissingVolumeError as error:
                return Outcome("missing_volume", detail=str(error))
            except ArchiveUnsupportedError as error:
                return Outcome("unsupported", detail=str(error))
            except (
                ArchiveCorruptedError,
                ArchiveNotFoundError,
                ArchiveParsingError,
            ) as error:
                return Outcome("failed", detail=str(error))
            except SevenZipNotFoundError:
                raise
            except ArchiveError:
                continue
            # A one-volume Split is a lone numbered file, not an archive set.
            if archive_type and archive_type.lower() == "split" and (volumes or 0) < 2:
                return Outcome("unsupported", detail="lone numbered file")
            if candidate == "":
                # Readable headers prove nothing about an encrypted payload:
                # leave the password to extraction, which tries the book.
                return Outcome("ok", None, None, volumes=volumes)
            return Outcome("ok", candidate, self._ref(candidate, book), volumes=volumes)
        return Outcome("password" if saw_password else "failed")

    def remember(self, password: str) -> None:
        destination = self.save_destination() if self.save_destination else "global"
        add_to_folder = getattr(self.book, "add_folder_password", None)
        if destination == "run":
            # This run only: tried from now on, saved to no book.
            use_for_run = getattr(self.book, "use_for_run", None)
            if use_for_run is not None:
                use_for_run(password)
        elif destination == "folder" and add_to_folder is not None:
            add_to_folder(password)
        else:
            self.book.add_password(password)
        if self.on_learn is not None:
            self.on_learn()
