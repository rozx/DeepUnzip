"""
The settings of the graphical program: every decision of the Settings page,
no toolkit.
图形界面程序的设置：设置页的所有决定都在这里，不依赖图形工具包。

`SettingsController` holds the two choices the engine already has (the
language, and what happens to extracted originals), saves them through
`settings_store`, and gives the page what it shows (`view()`): the choices,
the note about the next start, the open confirmation, a failed save, and the
About data. The page renders that and calls the methods here for what the
user does.

- The language is only saved here. The program takes it at its next start
  (`app.main`); the texts of the running program do not change.
- `recycle_bin` is the callable the queue's controller asks when each entry
  starts, so a running entry keeps the mode it started with.
- Permanent deletion is stored only after `confirm_permanent_delete`.
- A choice that cannot be saved still applies until the program closes.

The controller is created before the language of the run is set, so nothing
asks for a text before `view()`.
See openspec/changes/archive/2026-11-29-add-gui-settings/design.md.
"""

import json
import os
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Mapping, Optional

import deepunzip
from deepunzip.classes.PasswordBook import BOOK_FILENAME
from deepunzip.gui import links
from deepunzip.gui.settings_store import (
    FILE_NAME,
    LANGUAGE_CHOICES,
    SYSTEM,
    Settings,
    SettingsStore,
)
from deepunzip.modules import i18n, program_folder
from deepunzip.modules.cloak_rule_store import USER_RULES_FILENAME
from deepunzip.modules.i18n import t

# The variable that comes before the saved language (`i18n.resolve_language`).
LANGUAGE_VARIABLE = "DEEPUNZIP_LANG"
_RESTART_NOTE = "gui.settings.language.restart"


@dataclass(frozen=True)
class Choice:
    """One language the page offers."""

    value: str
    # "Follow the system" in the language of the run; a language in its own.
    text: str


@dataclass(frozen=True)
class Link:
    text: str
    url: str
    tip: str


@dataclass(frozen=True)
class AboutView:
    # The product name with the program version.
    product: str
    # Who made it.
    author: str
    # The bundled 7-Zip with its version; empty when it is not known.
    seven_zip: str
    # The program folder, and which files are kept in it.
    folder: str
    folder_note: str
    # Set when the folder could not be opened.
    open_failed: str
    links: tuple[Link, ...]


@dataclass(frozen=True)
class SettingsView:
    """What the Settings page shows."""

    languages: tuple[Choice, ...]
    # The value of the chosen language.
    language: str
    # When a changed language applies; one line per note.
    language_notes: tuple[str, ...]
    # The stored choice: False is the recycle bin.
    permanent_delete: bool
    # The question "delete permanently?" is open.
    confirming: bool
    # Where extracted files go by default: into each input folder, or into
    # `output_folder` ("" while they go into each input folder).
    output_inside: bool
    output_folder: str
    # Why the choices could not be saved; empty when they were.
    save_error: str
    about: AboutView


def bundled_seven_zip_version(manifest: Optional[Path] = None) -> Optional[str]:
    """The version of the bundled 7-Zip, from `7z/manifest.json`.

    The manifest is in the repository for a source run and in the bundled
    data of a packaged program when the build puts it there. None when it
    cannot be read.
    """
    if manifest is None:
        if getattr(sys, "frozen", False):
            bundled = getattr(sys, "_MEIPASS", None)
            if not bundled:
                return None
            root = Path(bundled)
        else:
            root = Path(deepunzip.__file__).resolve().parent.parent
        manifest = root / "7z" / "manifest.json"
    try:
        with open(manifest, encoding="utf-8") as handle:
            version = json.load(handle).get("version")
    except (OSError, ValueError, AttributeError, RecursionError):
        return None
    if not isinstance(version, str) or not version.strip():
        return None
    return version.strip()


def _text_in(language: str, key: str) -> str:
    """The text of `key` in `language`, whatever the language of the run."""
    entry = i18n.CATALOG[key]
    return entry.get(language, entry["en"])


class SettingsController:
    """The choices of the Settings page, and what the page shows."""

    def __init__(
        self,
        store: Optional[SettingsStore] = None,
        env: Optional[Mapping[str, str]] = None,
        system_language: Callable[[], Optional[str]] = i18n.system_language,
        seven_zip_version: Callable[[], Optional[str]] = bundled_seven_zip_version,
    ) -> None:
        """The saved choices are read here, once. `env`, `system_language`
        and `seven_zip_version` are for tests."""
        self._store = store or SettingsStore()
        self._env = os.environ if env is None else env
        self._system_language = system_language
        self._seven_zip_version = seven_zip_version
        self._settings = self._store.load()
        # The language choice this start of the program was made with.
        self._language_at_start = self._settings.language
        self._confirming = False
        # (path, reason) of the save that failed last, when none worked since.
        self._save_failure: Optional[tuple[str, str]] = None
        self._open_failed = False
        # Looked up at the first view, then kept: the page asks for its view
        # after every change.
        self._seven_zip_known = False
        self._seven_zip: Optional[str] = None
        self._listeners: list[Callable[[], None]] = []

    # ------------------------------
    # What the program asks
    # ------------------------------

    @property
    def language(self) -> str:
        """The saved language choice: "system" or a language. `app.main`
        gives it to `i18n.resolve_language` before the first view is built."""
        return self._settings.language

    def recycle_bin(self) -> bool:
        """True: extracted originals go to the recycle bin. The queue's
        controller asks this when each entry starts."""
        return not self._settings.permanent_delete

    def subscribe(self, listener: Callable[[], None]) -> None:
        """Call `listener` after each change of what `view()` returns."""
        self._listeners.append(listener)

    # ------------------------------
    # What the user does
    # ------------------------------

    def choose_language(self, choice: str) -> None:
        """Save a language choice; it applies at the next start."""
        if choice not in LANGUAGE_CHOICES or choice == self._settings.language:
            return
        self._store_choices(replace(self._settings, language=choice))

    @property
    def output_folder(self) -> Optional[str]:
        """The default folder for extracted files; None: into each input
        folder. The queue's controller asks it (`default_output_folder`)."""
        return self._settings.output_folder

    def choose_output_inside(self) -> None:
        """Extracted files go into each input folder again."""
        if self._settings.output_folder is None:
            self._changed()
            return
        self._store_choices(replace(self._settings, output_folder=None))

    def picked_output_folder(self, folder: str) -> None:
        """The folder the user picked for extracted files; "" when the
        pick was cancelled, which leaves the choice as it was (the page is
        drawn again, so a radio button that was pressed goes back)."""
        if not folder or folder == self._settings.output_folder:
            self._changed()
            return
        self._store_choices(replace(self._settings, output_folder=folder))

    def choose_deletion(self, permanent: bool) -> None:
        """The recycle bin is taken at once; permanent deletion opens the
        question and is stored by `confirm_permanent_delete`."""
        if permanent:
            self._confirming = not self._settings.permanent_delete
            self._changed()
            return
        self._confirming = False
        if self._settings.permanent_delete:
            self._store_choices(replace(self._settings, permanent_delete=False))
        else:
            self._changed()

    def confirm_permanent_delete(self) -> None:
        """The answer "yes" to the open question."""
        if not self._confirming:
            return
        self._confirming = False
        self._store_choices(replace(self._settings, permanent_delete=True))

    def cancel_permanent_delete(self) -> None:
        """The answer "no", also when the question is closed."""
        if not self._confirming:
            return
        self._confirming = False
        self._changed()

    def folder_opened(self, opened: bool) -> None:
        """The page asked the system to open the program folder."""
        self._open_failed = not opened
        self._changed()

    # ------------------------------
    # What the page shows
    # ------------------------------

    def view(self) -> SettingsView:
        failure = self._save_failure
        return SettingsView(
            languages=tuple(
                Choice(value, t(f"gui.settings.language.{value}"))
                for value in LANGUAGE_CHOICES
            ),
            language=self._settings.language,
            language_notes=self._language_notes(),
            permanent_delete=self._settings.permanent_delete,
            confirming=self._confirming,
            output_inside=self._settings.output_folder is None,
            output_folder=self._settings.output_folder or "",
            save_error=(
                ""
                if failure is None
                else t("gui.settings.save_failed", path=failure[0], error=failure[1])
            ),
            about=self._about(),
        )

    def _language_notes(self) -> tuple[str, ...]:
        """A changed language applies at the next start: said in the
        language of the run and, once the choice differs from the one this
        start was made with, in the language that was chosen."""
        current = i18n.get_language()
        notes = [_text_in(current, _RESTART_NOTE)]
        choice = self._settings.language
        if choice != self._language_at_start:
            chosen = choice if choice != SYSTEM else self._system_language() or "en"
            if chosen != current:
                notes.append(_text_in(chosen, _RESTART_NOTE))
        override = i18n.normalize_language(self._env.get(LANGUAGE_VARIABLE, ""))
        if override is not None:
            # The saved choice has no effect while the variable is set.
            notes.append(
                t(
                    "gui.settings.language.override",
                    variable=LANGUAGE_VARIABLE,
                    language=t(f"gui.settings.language.{override}"),
                )
            )
        return tuple(notes)

    def _about(self) -> AboutView:
        folder = str(program_folder.program_folder())
        if not self._seven_zip_known:
            self._seven_zip = self._seven_zip_version()
            self._seven_zip_known = True
        version = self._seven_zip
        pages = (
            ("gui.link.project", links.PROJECT_URL),
            ("gui.link.issue", links.ISSUE_URL),
            ("gui.settings.about.releases", links.RELEASES_URL),
            ("gui.settings.about.license", links.LICENSE_URL),
        )
        return AboutView(
            product=t("version", product=t("product"), version=deepunzip.__version__),
            author=t("gui.settings.about.author", author=deepunzip.__author__),
            seven_zip=(
                t("gui.settings.about.seven_zip", version=version) if version else ""
            ),
            folder=folder,
            folder_note=t(
                "gui.settings.about.folder_note",
                passwords=BOOK_FILENAME,
                rules=USER_RULES_FILENAME,
                settings=FILE_NAME,
            ),
            open_failed=(
                t("gui.result.open_failed", path=folder) if self._open_failed else ""
            ),
            links=tuple(
                Link(t(key), url, t("gui.link.tip", url=url)) for key, url in pages
            ),
        )

    # ------------------------------
    # Saving
    # ------------------------------

    def _store_choices(self, chosen: Settings) -> None:
        """Take the choices and save them. They apply also when the save
        fails; the page then says that they could not be saved."""
        self._settings = chosen
        try:
            self._store.save(chosen)
        except OSError as failed:
            self._save_failure = (self._store.path, failed.strerror or str(failed))
        else:
            self._save_failure = None
        self._changed()

    def _changed(self) -> None:
        for listener in list(self._listeners):
            listener()
