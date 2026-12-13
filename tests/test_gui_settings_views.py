"""The Settings page on the offscreen platform: it shows what the settings
controller says and passes on what is pressed. Skipped without PySide6.

Every rule of the page is tested without the toolkit in
tests/test_gui_settings.py; here only the rendering and the forwarding are.
No test opens a system dialog, a browser or a file manager.
"""

import json
import os
import subprocess
import sys

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402

import deepunzip  # noqa: E402
from deepunzip.gui import links, settings_store  # noqa: E402
from deepunzip.gui.controller import Controller  # noqa: E402
from deepunzip.gui.settings import SettingsController  # noqa: E402
from deepunzip.gui.settings_store import Settings, SettingsStore  # noqa: E402
from deepunzip.gui.views import rail as rail_module  # noqa: E402
from deepunzip.gui.views import services as services_module  # noqa: E402
from deepunzip.gui.views.main_window import MainWindow  # noqa: E402
from deepunzip.gui.views.settings_page import (  # noqa: E402
    SettingsPage,
    add_settings_page,
)
from deepunzip.modules import i18n  # noqa: E402

from qt_support import Recorder, application, process_events  # noqa: E402

PACKAGE_HOME = os.path.dirname(os.path.dirname(os.path.abspath(deepunzip.__file__)))


class _ReadOnlyStore(SettingsStore):
    def save(self, chosen):
        raise PermissionError(13, "Permission denied", self.path)


class Shown:
    """A Settings page on a settings controller of the temporary program
    folder."""

    def __init__(self, recorder=None, **options):
        options.setdefault("env", {})
        options.setdefault("system_language", lambda: "en")
        options.setdefault("seven_zip_version", lambda: "26.03")
        self.recorder = recorder or Recorder()
        self.settings = SettingsController(**options)
        self.page = SettingsPage(self.settings, self.recorder.services())
        self.page.resize(900, 700)
        self.page.show()
        process_events()

    def close(self):
        self.page.close()
        self.page.deleteLater()
        process_events()


@pytest.fixture
def shown(program_dir):
    application()
    pages = []

    def show(recorder=None, **options):
        pages.append(Shown(recorder, **options))
        return pages[-1]

    yield show
    for page in pages:
        page.close()


def _click(widget):
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton)
    process_events()


def _file(program_dir):
    path = program_dir / settings_store.FILE_NAME
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _checked(buttons):
    return [value for value, button in buttons.items() if button.isChecked()]


# ------------------------------
# The two choices
# ------------------------------


def test_first_start_shows_follow_the_system_and_the_recycle_bin(shown):
    ui = shown()
    page = ui.page

    assert list(page.language_buttons) == ["system", "en", "zh", "zh-TW", "ja", "ko"]
    assert [button.text() for button in page.language_buttons.values()] == [
        "Follow the system",
        "English",
        "简体中文",
        "繁體中文",
        "日本語",
        "한국어",
    ]
    assert _checked(page.language_buttons) == ["system"]
    assert page.recycle_button.isChecked() and not page.permanent_button.isChecked()
    assert page.recycle_button.text() == "Move to the recycle bin"
    assert page.permanent_button.text() == "Delete permanently"
    assert page.language_notes.text() == (
        "A changed language applies the next time the program starts."
    )
    assert page.notice.isHidden()
    assert page.confirmation() is None


def test_saved_choices_are_shown(shown, program_dir):
    SettingsStore().save(Settings(language="ja", permanent_delete=True))

    page = shown().page

    assert _checked(page.language_buttons) == ["ja"]
    assert page.permanent_button.isChecked() and not page.recycle_button.isChecked()


def test_choosing_a_language_saves_it_and_says_when_it_applies(shown, program_dir):
    ui = shown()

    _click(ui.page.language_buttons["ja"])

    assert _file(program_dir)["language"] == "ja"
    assert _checked(ui.page.language_buttons) == ["ja"]
    assert ui.page.language_notes.text().splitlines() == [
        "A changed language applies the next time the program starts.",
        i18n.CATALOG["gui.settings.language.restart"]["ja"],
    ]
    # The page itself stays in the language it was built in.
    assert ui.page.recycle_button.text() == "Move to the recycle bin"


def test_permanent_deletion_asks_first_and_is_stored_when_confirmed(shown, program_dir):
    ui = shown()

    _click(ui.page.permanent_button)

    question = ui.page.confirmation()
    assert question is not None and question.isVisible()
    assert question.windowModality() == Qt.WindowModality.NonModal
    assert question.confirm_button.text() == "Delete permanently"
    assert question.keep_button.text() == "Keep the recycle bin"
    assert question.keep_button.isDefault()
    # Not stored yet: the page still shows the recycle bin.
    assert ui.page.recycle_button.isChecked()
    assert ui.settings.recycle_bin() is True
    assert _file(program_dir) is None

    _click(question.confirm_button)

    assert ui.page.confirmation() is None
    assert ui.page.permanent_button.isChecked()
    assert ui.settings.recycle_bin() is False
    assert _file(program_dir)["permanent_delete"] is True


def test_declining_keeps_the_recycle_bin(shown, program_dir):
    ui = shown()
    _click(ui.page.permanent_button)

    _click(ui.page.confirmation().keep_button)

    assert ui.page.confirmation() is None
    assert ui.page.recycle_button.isChecked()
    assert ui.settings.view().confirming is False
    assert ui.settings.recycle_bin() is True
    assert _file(program_dir) is None


def test_closing_the_question_is_the_answer_no(shown, program_dir):
    ui = shown()
    _click(ui.page.permanent_button)

    ui.page.confirmation().reject()  # Escape and the close button end here
    process_events()

    assert ui.page.confirmation() is None
    assert ui.page.recycle_button.isChecked()
    assert ui.settings.view().confirming is False
    assert _file(program_dir) is None


def test_the_question_is_asked_again_after_it_was_declined(shown, program_dir):
    ui = shown()
    _click(ui.page.permanent_button)
    _click(ui.page.confirmation().keep_button)

    _click(ui.page.permanent_button)
    _click(ui.page.confirmation().confirm_button)

    assert ui.page.permanent_button.isChecked()
    assert _file(program_dir)["permanent_delete"] is True


def test_a_question_the_controller_withdrew_is_closed(shown, program_dir):
    ui = shown()
    _click(ui.page.permanent_button)
    question = ui.page.confirmation()

    ui.settings.choose_deletion(False)

    assert ui.page.confirmation() is None
    assert not question.isVisible()
    assert ui.settings.recycle_bin() is True
    # The closed question reported no answer of its own.
    assert ui.settings.view().confirming is False
    process_events()
    assert ui.page.recycle_button.isChecked()


def test_going_back_to_the_recycle_bin_asks_nothing(shown, program_dir):
    SettingsStore().save(Settings(permanent_delete=True))
    ui = shown()

    _click(ui.page.recycle_button)

    assert ui.page.confirmation() is None
    assert ui.page.recycle_button.isChecked()
    assert _file(program_dir)["permanent_delete"] is False


def test_a_choice_that_could_not_be_saved_is_reported_on_the_page(shown, program_dir):
    ui = shown(store=_ReadOnlyStore())

    _click(ui.page.language_buttons["ko"])

    assert not ui.page.notice.isHidden()
    # The path may wrap after a separator; the text is the controller's.
    shown_text = ui.page.notice_text.text().replace("​", "")
    assert shown_text == ui.settings.view().save_error
    assert "Permission denied" in shown_text
    assert _checked(ui.page.language_buttons) == ["ko"]


# ------------------------------
# About
# ------------------------------


def test_about_shows_the_versions_and_the_program_folder(shown, program_dir):
    page = shown().page

    assert page.product.text() == f"DeepUnzip {deepunzip.__version__}"
    assert page.seven_zip.text() == "Bundled 7-Zip 26.03"
    assert not page.seven_zip.isHidden()
    assert page.folder.full_text() == str(program_dir)
    assert "deepunzip-gui-settings.json" in page.folder_note.text()
    assert page.open_failed.isHidden()


def test_about_shows_the_program_version_alone_when_7zip_is_not_known(shown):
    page = shown(seven_zip_version=lambda: None).page

    assert page.product.text() == f"DeepUnzip {deepunzip.__version__}"
    assert page.seven_zip.isHidden()


def test_the_program_folder_is_opened_through_the_services(shown, program_dir):
    recorder = Recorder()
    ui = shown(recorder)

    _click(ui.page.open_folder_button)

    assert recorder.folders == [str(program_dir)]
    assert ui.page.open_failed.isHidden()


def test_a_folder_that_could_not_be_opened_is_reported(shown, program_dir):
    ui = shown(Recorder(opens=False))

    _click(ui.page.open_folder_button)

    assert not ui.page.open_failed.isHidden()
    assert ui.page.open_failed.text().replace("​", "") == (
        f"Could not open the folder: {program_dir}"
    )


def test_the_four_links_open_in_the_system_browser(shown):
    recorder = Recorder()
    ui = shown(recorder)

    assert [button.text() for button in ui.page.link_buttons] == [
        "Project page",
        "Report a problem",
        "Release notes",
        "License",
    ]
    for button in ui.page.link_buttons:
        _click(button)

    assert recorder.urls == [
        "https://github.com/rozx/DeepUnzip",
        "https://github.com/rozx/DeepUnzip/issues/new",
        "https://github.com/rozx/DeepUnzip/releases",
        "https://github.com/rozx/DeepUnzip/blob/main/LICENSE",
    ]
    assert ui.page.link_buttons[3].toolTip() == (
        "Opens in your browser: https://github.com/rozx/DeepUnzip/blob/main/LICENSE"
    )


def test_the_rail_and_the_page_link_to_the_same_addresses():
    assert services_module.PROJECT_URL == links.PROJECT_URL
    assert services_module.ISSUE_URL == links.ISSUE_URL


# ------------------------------
# Language of the page
# ------------------------------


def test_every_label_is_in_the_language_set_before_the_page_is_built(shown):
    i18n.set_language("ja")

    page = shown().page

    texts = {label.text() for label in page.findChildren(QLabel)}
    assert {"設定", "言語", "展開済みの元ファイル", "このプログラムについて"} <= texts
    assert page.language_buttons["system"].text() == "システムに合わせる"
    assert page.language_buttons["ko"].text() == "한국어"
    assert page.permanent_button.text() == "完全に削除"
    assert page.open_folder_button.text() == "フォルダーを開く"
    assert page.seven_zip.text() == "同梱の 7-Zip 26.03"


# ------------------------------
# In the window
# ------------------------------


@pytest.fixture
def window(program_dir):
    application()
    recorder = Recorder()
    opened = MainWindow(Controller(), recorder.services())
    opened.show()
    process_events()
    yield opened, recorder
    opened.close()
    opened.deleteLater()
    process_events()


def test_the_page_is_added_to_the_rail_at_the_place_of_settings(window):
    opened, recorder = window
    settings = SettingsController(env={})

    page = add_settings_page(opened, settings, recorder.services())
    # Added after Settings, and still before it in the rail.
    opened.add_page("Rules", QLabel("rules"), rail_module.ORDER_RULES)

    titles = [button.text() for button in opened.rail.page_buttons()]
    assert titles == ["Tasks", "Global passwords", "Rules", "Settings"]
    assert opened.pages.currentWidget() is opened.tasks

    _click(opened.rail.page_buttons()[-1])

    assert opened.pages.currentWidget() is page


def test_the_question_belongs_to_the_window_the_page_is_in(window):
    opened, recorder = window
    page = add_settings_page(opened, SettingsController(env={}), recorder.services())
    opened.show_page(page)
    process_events()

    _click(page.permanent_button)

    assert page.confirmation().parent() is opened
    _click(page.confirmation().keep_button)
    assert page.confirmation() is None


def test_the_window_stays_usable_while_the_question_is_open(window):
    """Pause, Cancel and the close button must work during a batch, so the
    question is not modal (its modality is checked where it is first shown).
    Here: what is pressed in the window meanwhile is taken, and the question
    stays the one question."""
    opened, recorder = window
    settings = SettingsController(env={})
    page = add_settings_page(opened, settings, recorder.services())
    opened.show_page(page)
    process_events()
    _click(page.permanent_button)
    question = page.confirmation()

    _click(page.permanent_button)  # pressed again: still the one question
    assert page.confirmation() is question
    _click(page.language_buttons["ko"])
    assert settings.language == "ko"
    _click(opened.rail.tasks)
    assert opened.pages.currentWidget() is opened.tasks
    assert page.confirmation() is question and question.isVisible()

    _click(question.confirm_button)

    assert page.confirmation() is None
    assert settings.recycle_bin() is False


def test_pressing_the_recycle_bin_closes_the_open_question(window):
    opened, recorder = window
    settings = SettingsController(env={})
    page = add_settings_page(opened, settings, recorder.services())
    opened.show_page(page)
    process_events()
    _click(page.permanent_button)

    _click(page.recycle_button)

    assert page.confirmation() is None
    assert settings.view().confirming is False
    assert settings.recycle_bin() is True


def _start_program(program_folder, language=None):
    """Start the real program without its event loop; it prints the rail,
    the pages, the checked choices and what the queue's controller is told
    about the recycle bin."""
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from deepunzip.modules import program_folder\n"
        "folder = Path(sys.argv.pop(1))\n"
        "program_folder.program_folder = lambda: folder\n"
        "from deepunzip.gui import app, controller\n"
        "from deepunzip.gui.views import application, main_window, settings_page\n"
        "given = {}\n"
        "real = controller.Controller.__init__\n"
        "def init(self, *args, **options):\n"
        "    given.update(options)\n"
        "    real(self, *args, **options)\n"
        "controller.Controller.__init__ = init\n"
        "def no_event_loop(self):\n"
        "    window = [w for w in self.topLevelWidgets()\n"
        "              if isinstance(w, main_window.MainWindow)][0]\n"
        "    print('|'.join(b.text() for b in window.rail.page_buttons()))\n"
        "    pages = [window.pages.widget(i) for i in range(window.pages.count())]\n"
        "    page = [p for p in pages\n"
        "            if isinstance(p, settings_page.SettingsPage)][0]\n"
        "    print('|'.join(value for value, button in\n"
        "                   page.language_buttons.items() if button.isChecked()))\n"
        "    print(page.permanent_button.isChecked())\n"
        "    print(given['recycle_bin']())\n"
        "    return 0\n"
        "application.Application.exec = no_event_loop\n"
        "sys.exit(app.main([]))\n"
    )
    environment = {
        name: value for name, value in os.environ.items() if name != "DEEPUNZIP_LANG"
    }
    environment.update(QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
    if language is not None:
        environment["DEEPUNZIP_LANG"] = language
    done = subprocess.run(
        [sys.executable, "-c", code, str(program_folder)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        env=environment,
        cwd=PACKAGE_HOME,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


def _first_and_last(rail):
    """Tasks is the first page of the rail and Settings the last, whatever
    pages are between them."""
    titles = rail.split("|")
    return titles[0], titles[-1]


def test_the_program_starts_with_the_saved_choices(tmp_path):
    SettingsStore(str(tmp_path / settings_store.FILE_NAME)).save(
        Settings(language="ko", permanent_delete=True)
    )

    lines = _start_program(tmp_path)

    # In the saved language, with the Settings page last in the rail.
    assert _first_and_last(lines[0]) == ("작업", "설정")
    assert lines[1] == "ko"
    assert lines[2] == "True"
    # The queue's controller is told: not to the recycle bin.
    assert lines[3] == "False"


def test_the_environment_variable_beats_the_saved_language_of_the_program(tmp_path):
    SettingsStore(str(tmp_path / settings_store.FILE_NAME)).save(
        Settings(language="ko")
    )

    lines = _start_program(tmp_path, language="en")

    # The program as it starts has all four pages, in this order.
    assert lines[0] == "Tasks|Global passwords|Rename rules|Settings"
    assert lines[1:] == ["ko", "False", "True"]


def test_the_program_starts_with_the_defaults_and_writes_no_file(tmp_path):
    (tmp_path / settings_store.FILE_NAME).write_bytes(b"{not json")

    lines = _start_program(tmp_path, language="en")

    assert _first_and_last(lines[0]) == ("Tasks", "Settings")
    assert lines[1:] == ["system", "False", "True"]
    # Starting does not repair or rewrite the damaged file.
    assert (tmp_path / settings_store.FILE_NAME).read_bytes() == b"{not json"
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        settings_store.FILE_NAME
    ]


# ------------------------------
# Where extracted files go by default
# ------------------------------


def test_extracted_files_go_into_each_input_folder_at_first(shown):
    page = shown().page

    assert page.output_inside_button.isChecked()
    assert not page.output_folder_button.isChecked()
    assert page.output_folder.isHidden()


def test_choosing_one_folder_asks_for_it_and_stores_it(shown, tmp_path):
    folder = str(tmp_path / "out")
    ui = shown(Recorder(folder=folder))

    _click(ui.page.output_folder_button)

    assert ui.recorder.asked and ui.recorder.asked[-1][0] == "folder"
    assert ui.settings.output_folder == folder
    assert ui.page.output_folder_button.isChecked()
    assert ui.page.output_folder.full_text() == folder
    assert ui.page.output_change_button.isVisible()


def test_a_cancelled_pick_keeps_each_input_folder(shown):
    ui = shown(Recorder(folder=""))

    _click(ui.page.output_folder_button)

    assert ui.settings.output_folder is None
    assert ui.page.output_inside_button.isChecked()


def test_going_back_to_each_input_folder(shown, tmp_path):
    ui = shown(Recorder(folder=str(tmp_path / "out")))
    _click(ui.page.output_folder_button)

    _click(ui.page.output_inside_button)

    assert ui.settings.output_folder is None
    assert ui.page.output_folder.isHidden()


def test_the_queue_follows_the_default_folder_of_the_settings(program_dir, tmp_path):
    """The window's controller asks the settings for the folder, and is told
    when it changes (`app._controller_for`)."""
    from deepunzip.gui import app

    mods = tmp_path / "in" / "mods"
    mods.mkdir(parents=True)
    settings = SettingsController(env={})
    controller = app._controller_for(settings, None)
    controller.add_paths([str(mods)])
    assert controller.entries[0].output_dir == str(mods / "unzipped")

    settings.picked_output_folder(str(tmp_path / "out"))

    assert controller.entries[0].output_dir == str(tmp_path / "out" / "mods")


# ------------------------------
# Quick-open and default archiver
# ------------------------------


class _FakeAssociations:
    def __init__(self, *, platform_key="linux", available=True, needs_settings=False):
        self.platform_key = platform_key
        self.available = available
        self.system_settings_url = (
            "ms-settings:defaultapps?registeredAppUser=DeepUnzip"
            if platform_key == "windows"
            else ""
        )
        self.defaults = set()
        self.needs_settings = needs_settings

    def statuses(self):
        from deepunzip.gui import file_associations as fa

        return {
            fmt.id: (fa.STATUS_DEFAULT if fmt.id in self.defaults else fa.STATUS_OTHER)
            for fmt in fa.ARCHIVE_FORMATS
        }

    def set_defaults(self, format_ids, previous):
        from deepunzip.gui import file_associations as fa

        for fid in format_ids:
            self.defaults.add(fid)
        return fa.AssociationOutcome(
            changed=tuple(format_ids),
            previous_handlers=dict(previous),
            needs_system_settings=self.needs_settings,
            settings_url=self.system_settings_url,
        )

    def unset_defaults(self, format_ids, previous):
        from deepunzip.gui import file_associations as fa

        changed = []
        for fid in format_ids:
            if fid in self.defaults:
                self.defaults.remove(fid)
                changed.append(fid)
        return fa.AssociationOutcome(
            changed=tuple(changed),
            previous_handlers=dict(previous),
            needs_system_settings=self.needs_settings,
            settings_url=self.system_settings_url,
        )


def test_quick_open_checkboxes_toggle_and_save(shown, program_dir):
    ui = shown(associations=_FakeAssociations())
    page = ui.page

    assert not page.auto_extract_checkbox.isChecked()
    assert not page.auto_close_checkbox.isChecked()
    assert not page.auto_close_checkbox.isEnabled()

    _click(page.auto_extract_checkbox)
    assert page.auto_extract_checkbox.isChecked()
    assert page.auto_close_checkbox.isEnabled()
    assert _file(program_dir)["auto_extract_on_open"] is True

    _click(page.auto_close_checkbox)
    assert page.auto_close_checkbox.isChecked()
    assert _file(program_dir)["auto_close_after_extract"] is True


def test_default_archiver_card_sets_unsets_and_updates_badges(shown):
    backend = _FakeAssociations()
    ui = shown(associations=backend)
    page = ui.page

    assert list(page.format_checkboxes) == [
        "zip",
        "7z",
        "rar",
        "tar",
        "gz",
        "bz2",
        "xz",
    ]
    assert page.set_default_button.isEnabled()
    assert not page.unset_default_button.isEnabled()
    assert page.windows_settings_button.isHidden()

    # Uncheck everything, select only zip and 7z, then set as default.
    _click(page.select_all_button)
    assert not page.set_default_button.isEnabled()
    _click(page.format_checkboxes["zip"])
    _click(page.format_checkboxes["7z"])
    _click(page.set_default_button)

    assert backend.defaults == {"zip", "7z"}
    assert page.format_statuses["zip"].text() == "Default"
    assert page.format_statuses["7z"].text() == "Default"
    assert page.format_statuses["rar"].text() == "Not default"
    assert page.unset_default_button.isEnabled()
    assert not page.default_feedback.isHidden()

    _click(page.unset_default_button)
    assert backend.defaults == set()
    assert not page.unset_default_button.isEnabled()


def test_windows_default_archiver_opens_windows_settings_url(shown):
    recorder = Recorder()
    backend = _FakeAssociations(platform_key="windows", needs_settings=True)
    ui = shown(recorder, associations=backend)
    page = ui.page

    assert not page.windows_settings_button.isHidden()
    _click(page.set_default_button)

    assert recorder.urls == ["ms-settings:defaultapps?registeredAppUser=DeepUnzip"]


def test_source_run_default_archiver_card_is_read_only(shown):
    backend = _FakeAssociations(available=False)
    ui = shown(associations=backend)
    page = ui.page

    assert not page.set_default_button.isEnabled()
    assert not page.unset_default_button.isEnabled()
    assert not page.format_checkboxes["zip"].isEnabled()
