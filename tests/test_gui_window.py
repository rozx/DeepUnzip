"""The main window on the offscreen platform, on the fake 7-Zip of the
controller tests: it shows what is queued, runs a whole batch to its result,
shows the engine's questions without blocking itself, and closes in order.
Skipped without PySide6.

The views hold no decision, so these tests only check that the window shows
the view model and passes on what is pressed. No test opens a system dialog
or a browser, and none depends on timing.
"""

import os
import subprocess
import sys

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDropEvent, QFileOpenEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget  # noqa: E402

import deepunzip  # noqa: E402
import test_main  # noqa: E402
import test_password_scopes  # noqa: E402
from deepunzip.gui import theme  # noqa: E402
from deepunzip.gui import view_model as vm  # noqa: E402
from deepunzip.gui.bridge import QtThreads  # noqa: E402
from deepunzip.gui.controller import Controller  # noqa: E402
from deepunzip.gui.view_model import BatchState, EntryState  # noqa: E402
from deepunzip.gui.views import application as application_module  # noqa: E402
from deepunzip.gui.views import widgets  # noqa: E402
from deepunzip.gui.views.dialogs import PasswordDialog, RecoveryDialog  # noqa: E402
from deepunzip.gui.views.main_window import MainWindow  # noqa: E402
from deepunzip.gui.views.services import ISSUE_URL, PROJECT_URL  # noqa: E402
from deepunzip.modules import events as ev  # noqa: E402
from deepunzip.modules import i18n  # noqa: E402

from gui_support import make_root, states  # noqa: E402
from qt_support import (  # noqa: E402
    TIMEOUT,
    Recorder,
    application,
    process_events,
    process_until,
)

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py
locked = test_password_scopes.locked  # every <name>.7z needs a password


class Opened:
    """A window on a controller with real worker threads."""

    def __init__(self, recorder=None):
        self.recorder = recorder or Recorder()
        self.threads = QtThreads()
        self.controller = Controller(threads=self.threads)
        self.window = MainWindow(self.controller, self.recorder.services())
        self.window.show()
        process_events()

    @property
    def tasks(self):
        return self.window.tasks

    def add(self, paths):
        self.window.add_paths(paths)
        process_events()  # new cards are shown by a queued event

    def idle(self):
        return self.controller.batch_view().state is BatchState.IDLE

    def run_to_the_end(self):
        process_until(self.idle)
        assert self.threads.join(TIMEOUT) is True

    def close(self):
        if not self.idle():
            self.controller.cancel()
            process_until(self.idle)
        self.threads.join(TIMEOUT)
        self.window.close()
        self.window.deleteLater()
        process_events()


@pytest.fixture
def opened():
    application()
    windows = []

    def open_window(recorder=None):
        windows.append(Opened(recorder))
        return windows[-1]

    yield open_window
    for window in windows:
        window.close()
    ev.set_sink(None)


def _locked_root(locked, parent, name, password="secret"):
    root = parent / name
    root.mkdir()
    (root / f"{name}.7z").write_bytes(b"encrypted fixture")
    locked["needs"][f"{name}.7z"] = password
    return root


def _click(widget):
    """A real mouse click: it goes the way of the user's, so a window that
    is blocked by a modal dialog does not get it."""
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton)
    process_events()


# ------------------------------
# The queue
# ------------------------------


def test_empty_window_shows_the_drop_area_and_adding_shows_the_queue(
    opened, fake_7z, tmp_path
):
    a = make_root(fake_7z, tmp_path, "a")
    ui = opened()
    assert ui.tasks.body.currentWidget() is ui.tasks.empty
    assert ui.tasks.empty.title.text() == "Drop folders or archives here"
    assert not ui.tasks.top.isVisible()

    ui.add([str(a)])

    assert ui.tasks.body.currentWidget() is not ui.tasks.empty
    (card,) = ui.tasks.queue.cards()
    assert card.root.full_text() == str(a)
    assert card.state.text() == "Waiting"
    assert card.remove.isVisible() and not card.bar.isVisible()
    assert ui.tasks.top.start_button.text() == "Start (1)"
    assert ui.tasks.top.start_button.isEnabled()
    waiting = ui.tasks.detail.waiting
    assert ui.tasks.detail.currentWidget() is waiting
    assert waiting.output.full_text() == str(a / "unzipped")
    # Adding starts nothing and touches nothing.
    assert fake_7z["extracted"] == []
    assert os.listdir(a) == ["a.7z"]


def test_files_of_one_folder_are_listed_on_their_card(opened, fake_7z, tmp_path):
    mods = make_root(fake_7z, tmp_path, "mods", {"a.7z": {}, "b.7z": {}, "c.7z": {}})
    ui = opened()

    ui.add([str(mods / "a.7z"), str(mods / "b.7z")])

    (card,) = ui.tasks.queue.cards()
    assert card.root.full_text() == str(mods)
    assert card.files.texts() == ["a.7z", "b.7z"]
    assert ui.tasks.detail.waiting.added.texts() == ["a.7z", "b.7z"]


def test_path_that_does_not_exist_is_reported_and_not_queued(opened, tmp_path):
    ui = opened()

    ui.add([str(tmp_path / "typo")])

    assert ui.controller.entries == []
    assert ui.tasks.notice.isVisible()
    assert str(tmp_path / "typo") in ui.tasks.notice_text.text().replace(
        chr(0x200B), ""
    )


def test_dropping_folders_on_the_window_queues_them(opened, fake_7z, tmp_path):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    ui = opened()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(a)), QUrl.fromLocalFile(str(b))])
    drop = QDropEvent(
        QPoint(40, 40),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )

    ui.window.dropEvent(drop)

    assert states(ui.controller) == [("a", "waiting"), ("b", "waiting")]
    assert len(ui.tasks.queue.cards()) == 2
    assert fake_7z["extracted"] == []


def test_choosers_add_to_the_queue(opened, fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    b = make_root(fake_7z, tmp_path, "b")
    recorder = Recorder(folder=str(a), files=[str(b / "b.7z")])
    ui = opened(recorder)

    _click(ui.tasks.empty.folder_button)
    _click(ui.tasks.top.files_button)

    assert states(ui.controller) == [("a", "waiting"), ("b", "waiting")]
    assert [kind for kind, *_rest in recorder.asked] == ["folder", "files"]


def test_file_open_event_of_macos_goes_into_the_queue(opened, fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    ui = opened()
    app = application()
    app.on_file_open(ui.window.add_paths)

    QApplication.sendEvent(app, QFileOpenEvent(QUrl.fromLocalFile(str(a))))

    assert states(ui.controller) == [("a", "waiting")]
    assert fake_7z["extracted"] == []
    app.on_file_open(lambda paths: None)


def test_waiting_entry_is_removed_from_its_card_or_its_detail(
    opened, fake_7z, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    ui = opened()
    ui.add([str(a), str(b)])

    _click(ui.tasks.queue.cards()[0].remove)
    assert states(ui.controller) == [("b", "waiting")]

    _click(ui.tasks.detail.waiting.remove_button)
    assert ui.controller.entries == []
    assert ui.tasks.body.currentWidget() is ui.tasks.empty


def test_clicking_a_card_selects_its_entry(opened, fake_7z, tmp_path):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    ui = opened()
    ui.add([str(a), str(b)])
    first, second = ui.tasks.queue.cards()
    assert first.property("selected") is True

    _click(second)

    assert second.property("selected") is True and first.property("selected") is False
    assert ui.tasks.detail.waiting.root.full_text() == str(b)


def test_refused_output_folder_is_shown_next_to_the_choice(opened, fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    recorder = Recorder(folder=str(a))  # the input folder itself
    ui = opened(recorder)
    ui.add([str(a)])
    waiting = ui.tasks.detail.waiting

    _click(waiting.change)

    assert waiting.refusal.isVisible() and waiting.refusal.text()
    assert waiting.output.full_text() == str(a / "unzipped")
    assert not waiting.reset.isVisible()

    recorder.folder = str(tmp_path / "out")
    _click(waiting.change)

    assert not waiting.refusal.isVisible()
    assert waiting.output.full_text() == str(tmp_path / "out")
    _click(waiting.reset)
    assert waiting.output.full_text() == str(a / "unzipped")


# ------------------------------
# A batch
# ------------------------------


def test_one_whole_batch_reaches_the_finished_state(opened, fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    ui = opened()
    ui.add([str(a)])

    _click(ui.tasks.top.start_button)
    ui.run_to_the_end()

    assert states(ui.controller) == [("a", "done")]
    assert fake_7z["extracted"] == ["a.7z"]
    (card,) = ui.tasks.queue.cards()
    assert card.state.text() == "Done"
    # A finished entry can be removed from the queue; it is no longer running.
    assert card.remove.isVisible() and not card.bar.isVisible()
    finished = ui.tasks.detail.finished
    assert ui.tasks.detail.currentWidget() is finished
    assert finished.headline.text() == "Everything was extracted."
    assert finished.banner.property("status") == vm.RESOLVED
    assert finished.open_button.isEnabled()
    top = ui.tasks.top
    assert top.start_button.isVisible() and not top.start_button.isEnabled()
    assert top.start_button.text() == "Start"
    assert not top.cancel_button.isVisible()


def test_result_opens_the_output_folder_and_queues_the_root_again(
    opened, fake_7z, tmp_path
):
    a = make_root(fake_7z, tmp_path, "a", {"a.7z": {"a.txt": "a"}, "b.7z": {}})
    recorder = Recorder(opens=False)
    ui = opened(recorder)
    ui.add([str(a / "a.7z")])
    _click(ui.tasks.top.start_button)
    ui.run_to_the_end()
    finished = ui.tasks.detail.finished

    _click(finished.open_button)

    assert recorder.folders == [str(a / "unzipped")]
    assert finished.note.isVisible()  # it could not be opened, and says so

    recorder.opens = True
    _click(finished.open_button)
    assert not finished.note.isVisible()

    (a / "a.7z").write_bytes(b"dummy")  # the source is there again
    _click(finished.requeue_button)

    assert states(ui.controller) == [("a", "done"), ("a", "waiting")]
    assert ui.tasks.detail.currentWidget() is ui.tasks.detail.waiting


def test_failed_entry_says_why(opened, fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    ui = opened()
    ui.add([str(a)])
    os.remove(a / "a.7z")
    os.rmdir(a)

    _click(ui.tasks.top.start_button)

    finished = ui.tasks.detail.finished
    assert ui.tasks.detail.currentWidget() is finished
    assert finished.banner.property("status") == vm.FAILED
    assert str(a) in finished.headline.text().replace(chr(0x200B), "")
    assert not finished.open_button.isEnabled()


# ------------------------------
# The engine's questions
# ------------------------------


def test_password_dialog_offers_no_folder_book_where_there_is_none(opened):
    ui = opened()
    note = i18n.t("gui.password.folder_is_global")
    prompt = vm.PasswordPrompt(
        1, "/data", "x.7z", "?", folder_reason=vm.FOLDER_DATA, folder_note=note
    )
    dialog = PasswordDialog(prompt, ui.window)

    assert dialog.save_global.isChecked()
    assert not dialog.save_folder.isEnabled()
    # This run only is always there, but not the default here.
    assert not dialog.save_run.isHidden() and not dialog.save_run.isChecked()
    assert dialog.folder_note.text() == note
    assert dialog.destination() == vm.SAVE_GLOBAL
    dialog.close()


def test_password_dialog_offers_this_run_only_for_a_folder_with_a_book(opened):
    ui = opened()
    prompt = vm.PasswordPrompt(1, "/mods", "x.7z", "?")
    dialog = PasswordDialog(prompt, ui.window)

    assert not dialog.save_run.isHidden() and not dialog.save_run.isChecked()
    dialog.save_run.setChecked(True)
    assert dialog.destination() == vm.SAVE_RUN
    dialog.close()


def test_password_dialog_renders_the_note_it_is_given(opened):
    """The controller decides the reason and its text; the dialog shows it."""
    ui = opened()
    prompt = vm.PasswordPrompt(
        1, "/data", "x.7z", "?", folder_reason=vm.FOLDER_DATA, folder_note="given"
    )
    dialog = PasswordDialog(prompt, ui.window)
    assert dialog.folder_note.text() == "given"
    dialog.close()


def test_password_dialog_says_why_the_folder_book_is_unavailable(opened):
    ui = opened()
    note = i18n.t("gui.password.folder_linked_out")
    prompt = vm.PasswordPrompt(
        1,
        "/mods",
        "x.7z",
        "?",
        default_destination=vm.SAVE_RUN,
        folder_reason=vm.FOLDER_LINKED_OUT,
        folder_note=note,
    )
    dialog = PasswordDialog(prompt, ui.window)

    assert not dialog.save_folder.isEnabled()
    assert dialog.folder_note.text() == note
    # This run only: unlock without making the password global.
    assert not dialog.save_run.isHidden() and dialog.save_run.isChecked()
    assert dialog.destination() == vm.SAVE_RUN
    dialog.save_global.setChecked(True)
    assert dialog.destination() == vm.SAVE_GLOBAL
    dialog.close()


def test_password_dialog_answers_and_does_not_block_the_window(
    opened, locked, program_dir, tmp_path
):
    mods = _locked_root(locked, tmp_path, "mods", "typed")
    ui = opened()
    ui.add([str(mods)])
    _click(ui.tasks.top.start_button)
    process_until(lambda: ui.window.question() is not None)
    dialog = ui.window.question()

    assert isinstance(dialog, PasswordDialog) and dialog.isVisible()
    assert dialog.root.full_text() == str(mods)
    assert dialog.archive.full_text() == "mods.7z"
    # The dialog blocks nothing: no modal dialog is open anywhere.
    assert dialog.windowModality() == Qt.WindowModality.NonModal
    assert QApplication.activeModalWidget() is None
    # Shown as typed, and nothing typed cannot be used.
    assert dialog.field.echoMode() == QLineEdit.EchoMode.Normal
    assert dialog.save_global.isChecked() and not dialog.use_button.isEnabled()
    assert ui.tasks.queue.cards()[0].state.text() == "Needs an answer"

    dialog.field.setText("typed")
    dialog.save_folder.setChecked(True)
    _click(dialog.use_button)
    ui.run_to_the_end()

    assert ui.window.question() is None
    assert states(ui.controller) == [("mods", "done")]
    assert locked["tried"]["mods.7z"] == ["", "typed"]
    assert (mods / "passwords.txt").read_text(encoding="utf-8").split() == ["typed"]
    assert not (program_dir / "passwords.txt").exists()


def test_cancel_stays_usable_while_the_password_dialog_is_open(
    opened, locked, tmp_path
):
    mods = _locked_root(locked, tmp_path, "mods")
    ui = opened()
    ui.add([str(mods)])
    _click(ui.tasks.top.start_button)
    process_until(lambda: ui.window.question() is not None)

    _click(ui.tasks.top.cancel_button)  # a real click on the window behind
    ui.run_to_the_end()

    assert ui.window.question() is None
    assert states(ui.controller) == [("mods", "cancelled")]
    assert locked["tried"]["mods.7z"] == [""]


def test_a_question_and_the_end_of_a_batch_point_the_user_at_the_window(
    opened, locked, tmp_path, monkeypatch
):
    """Windows flashes the taskbar button, macOS bounces the Dock icon; the
    title says what waits, so a window in the background is not forgotten."""
    alerts = []
    monkeypatch.setattr(
        QApplication, "alert", lambda widget, msec=0: alerts.append(widget)
    )
    mods = _locked_root(locked, tmp_path, "mods")
    ui = opened()
    ui.add([str(mods)])
    assert ui.window.windowTitle() == "DeepUnzip"

    _click(ui.tasks.top.start_button)
    process_until(lambda: ui.window.question() is not None)

    assert alerts == [ui.window]
    assert ui.window.windowTitle() == "Answer needed – DeepUnzip"

    _click(ui.window.question().skip_button)
    ui.run_to_the_end()

    assert alerts == [ui.window, ui.window]
    assert ui.window.windowTitle() == "DeepUnzip"


@pytest.mark.parametrize(
    "press",
    [
        lambda dialog: _click(dialog.skip_button),
        lambda dialog: dialog.close(),
        lambda dialog: _click(dialog.skip_all_button),
    ],
    ids=["skip", "close", "skip all"],
)
def test_skipping_leaves_the_archive_unresolved(opened, locked, tmp_path, press):
    a = _locked_root(locked, tmp_path, "a")
    b = _locked_root(locked, tmp_path, "b")
    ui = opened()
    ui.add([str(a), str(b)])
    _click(ui.tasks.top.start_button)
    asked = []

    def answer_each():
        dialog = ui.window.question()
        if dialog is not None and dialog.prompt not in asked:
            asked.append(dialog.prompt)
            press(dialog)
        return ui.idle()

    process_until(answer_each)
    ui.threads.join(TIMEOUT)

    assert states(ui.controller) == [
        ("a", "done_unresolved"),
        ("b", "done_unresolved"),
    ]
    assert locked["tried"] == {"a.7z": [""], "b.7z": [""]}
    assert ui.window.question() is None


def test_skip_all_asks_only_once_in_the_batch(opened, locked, tmp_path):
    a = _locked_root(locked, tmp_path, "a")
    b = _locked_root(locked, tmp_path, "b")
    ui = opened()
    ui.add([str(a), str(b)])
    _click(ui.tasks.top.start_button)
    asked = []

    def answer_each():
        dialog = ui.window.question()
        if dialog is not None and dialog.prompt not in asked:
            asked.append(dialog.prompt)
            _click(dialog.skip_all_button)
        return ui.idle()

    process_until(answer_each)
    ui.threads.join(TIMEOUT)

    assert [prompt.archive for prompt in asked] == ["a.7z"]


def _recovery_prompt(**fields):
    values = dict(
        entry_id=1,
        root="/mods",
        restored=2,
        restored_text="Restored 2 source volumes",
        total=3,
        pending_text="3 renames are pending",
        renames=(("a.7z", "a.7z.cloaked"),),
        rename_lines=("a.7z ← a.7z.cloaked", "b.7z ← b.7z.cloaked"),
        more=1,
        more_text="… and 1 more",
        other_root="",
        other_root_text="",
        question="Revert these renames before starting?",
    )
    values.update(fields)
    return vm.RecoveryPrompt(**values)


def test_recovery_dialog_shows_the_renames_and_reports_the_answer(opened):
    ui = opened()
    answers = []

    def dialog_for(answer):
        dialog = RecoveryDialog(_recovery_prompt(), ui.window)
        dialog.answered.connect(answers.append)
        dialog.dismissed.connect(lambda: answers.append("closed"))
        dialog.show()
        answer(dialog)
        process_events()
        return dialog

    shown = dialog_for(lambda dialog: _click(dialog.keep_button))
    assert shown.renames.texts() == ["a.7z ← a.7z.cloaked", "b.7z ← b.7z.cloaked"]
    assert shown.windowModality() == Qt.WindowModality.NonModal
    assert shown.keep_button.isDefault()
    dialog_for(lambda dialog: _click(dialog.revert_button))
    dialog_for(lambda dialog: dialog.close())

    assert answers == [False, True, "closed"]


def test_interrupted_run_question_of_the_engine_is_shown_and_answered(
    opened, fake_7z, monkeypatch, tmp_path
):
    a = make_root(fake_7z, tmp_path, "a")
    reverted = []
    real = test_main.main.extract_files

    def extract_files(paths, **kwargs):
        question = test_main.main.RecoveryQuestion(
            str(a), 0, [(str(a / "x.7z"), str(a / "x.7z.cloaked"))], None
        )
        reverted.append(kwargs["recover"](question))
        return real(paths, **kwargs)

    monkeypatch.setattr(test_main.main, "extract_files", extract_files)
    ui = opened()
    ui.add([str(a)])
    _click(ui.tasks.top.start_button)
    process_until(lambda: ui.window.question() is not None)
    dialog = ui.window.question()

    assert isinstance(dialog, RecoveryDialog)
    assert len(dialog.renames.texts()) == 1 and "x.7z" in dialog.renames.texts()[0]
    _click(dialog.revert_button)
    ui.run_to_the_end()

    assert reverted == [True]
    assert states(ui.controller) == [("a", "done")]


# ------------------------------
# Closing
# ------------------------------


def test_window_without_a_batch_closes_at_once(opened, fake_7z, tmp_path):
    ui = opened()
    ui.add([str(make_root(fake_7z, tmp_path, "a"))])

    ui.window.close()

    assert not ui.window.isVisible()
    assert ui.window.close_dialog() is None


def test_closing_during_a_run_asks_then_cancels_and_closes_when_it_is_safe(
    opened, locked, tmp_path
):
    mods = _locked_root(locked, tmp_path, "mods")
    ui = opened()
    ui.add([str(mods)])
    _click(ui.tasks.top.start_button)
    process_until(lambda: ui.window.question() is not None)

    ui.window.close()
    process_events()

    confirm = ui.window.close_dialog()
    assert ui.window.isVisible() and confirm is not None and confirm.isVisible()
    assert not ui.idle()  # nothing is cancelled before the answer

    _click(confirm.stay_button)
    assert ui.window.isVisible() and ui.window.close_dialog() is None
    assert not ui.idle() and ui.window.question() is not None

    ui.window.close()
    process_events()
    _click(ui.window.close_dialog().confirm_button)
    process_until(lambda: not ui.window.isVisible())

    assert ui.idle()  # it closed only when the controller said it was safe
    assert ui.threads.join(TIMEOUT) is True
    assert states(ui.controller) == [("mods", "cancelled")]
    assert sorted(path.name for path in mods.iterdir()) == ["mods.7z"]


# ------------------------------
# Language, links, start
# ------------------------------


def test_file_name_is_never_read_as_markup():
    application()
    name = "<i>odd</i> & co.7z"

    path = widgets.ElidedLabel(name)
    line = widgets.label(name, wrap=True)

    assert path.full_text() == name
    assert path.textFormat() == Qt.TextFormat.PlainText
    assert line.textFormat() == Qt.TextFormat.PlainText
    assert path.toolTip() == "<qt>&lt;i&gt;odd&lt;/i&gt; &amp; co.7z</qt>"


def test_every_label_is_in_the_language_set_before_the_window_is_built(
    opened, fake_7z, tmp_path
):
    i18n.set_language("ja")
    ui = opened()
    ui.add([str(make_root(fake_7z, tmp_path, "a"))])

    assert ui.window.rail.tasks.text() == "タスク"
    assert ui.tasks.top.folder_button.text() == "フォルダーを追加…"
    assert ui.tasks.top.start_button.text() == "開始 (1)"
    assert ui.tasks.queue.cards()[0].state.text() == "待機中"
    assert ui.tasks.detail.waiting.remove_button.text() == "キューから削除"


def test_qt_own_texts_follow_the_language_where_qt_has_a_translation():
    app = application()

    assert application_module.install_qt_translation(app, "en") is None
    for language in ("zh", "zh-TW", "ja", "ko"):
        translator = application_module.install_qt_translation(app, language)
        assert translator is not None, language
        app.removeTranslator(translator)


def test_links_open_in_the_system_browser(opened):
    recorder = Recorder()
    ui = opened(recorder)

    _click(ui.window.rail.project_link)
    _click(ui.window.rail.issue_link)

    assert recorder.urls == [PROJECT_URL, ISSUE_URL]
    assert PROJECT_URL == "https://github.com/rozx/DeepUnzip"
    assert ISSUE_URL == "https://github.com/rozx/DeepUnzip/issues/new"
    assert ui.window.rail.version.text() == f"v{deepunzip.__version__}"
    assert ui.window.rail.product.text() == "DeepUnzip"


def test_program_arguments_go_into_the_queue_and_nothing_starts(tmp_path):
    folder = tmp_path / "mods"
    folder.mkdir()
    (folder / "a.7z").write_bytes(b"not an archive")
    # The program folder of the start is a temporary one: the pages read
    # the settings, the rules file and the global book from it.
    program = tmp_path / "program"
    program.mkdir()
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from deepunzip.modules import program_folder\n"
        "home = Path(sys.argv.pop(1))\n"
        "program_folder.program_folder = lambda: home\n"
        "from deepunzip.gui import app\n"
        "from deepunzip.gui.views import application, main_window\n"
        "def no_event_loop(self):\n"
        "    windows = [w for w in self.topLevelWidgets()\n"
        "               if isinstance(w, main_window.MainWindow)]\n"
        "    for card in windows[0].tasks.queue.cards():\n"
        "        print(card.root.full_text() + '|' + card.state.text())\n"
        "    return 0\n"
        "application.Application.exec = no_event_loop\n"
        "sys.exit(app.main(sys.argv[1:]))\n"
    )
    environment = dict(os.environ, QT_QPA_PLATFORM="offscreen", DEEPUNZIP_LANG="en")

    done = subprocess.run(
        [sys.executable, "-c", code, str(program), str(folder)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        env=environment,
        cwd=os.path.dirname(os.path.dirname(os.path.abspath(test_main.main.__file__))),
    )

    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [f"{folder}|Waiting"]
    assert sorted(os.listdir(folder)) == ["a.7z"]  # nothing was touched
    assert os.listdir(program) == []  # and starting wrote no file


def test_entry_state_reaches_every_view_while_it_runs(opened, fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    ui = opened()
    ui.add([str(a)])
    seen = []

    def look(change):
        entry = ui.controller.entries[0]
        if entry.state is EntryState.RUNNING and entry.live is not None:
            running = ui.tasks.detail.running
            seen.append(
                (
                    ui.tasks.detail.currentWidget() is running,
                    ui.tasks.queue.cards()[0].bar.isVisible(),
                    ui.tasks.top.cancel_button.isVisible(),
                )
            )

    ui.controller.subscribe(look)
    _click(ui.tasks.top.start_button)
    ui.run_to_the_end()

    assert seen and seen[-1] == (True, True, True)


def test_the_title_bar_is_dark_like_the_window(monkeypatch):
    """On Windows 11 and macOS the title bar follows the system's light or
    dark setting unless the program says which it is."""
    from PySide6.QtGui import QStyleHints

    asked = []
    monkeypatch.setattr(QStyleHints, "setColorScheme", lambda self, s: asked.append(s))

    application_module.apply_look(application())

    assert asked == [Qt.ColorScheme.Dark]


def test_every_platform_gets_the_same_widget_style():
    """The theme is drawn and measured with Fusion. Left to itself Qt takes
    the platform's style (windows11 draws larger controls), and the rules
    form no longer fitted the smallest window on Windows."""
    app = application()
    app.setStyle("Windows")

    application_module.apply_look(app)

    assert app.styleSheet() == theme.style_sheet()
    # Under a style sheet Qt wraps the style; the base style shows without it.
    app.setStyleSheet("")
    try:
        assert app.style().name().lower() == "fusion"
    finally:
        app.setStyleSheet(theme.style_sheet())


# ------------------------------
# Removing finished entries, and Clear
# ------------------------------


def test_a_finished_entry_is_removed_from_its_card_or_its_result(
    opened, fake_7z, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    ui = opened()
    ui.add([str(a), str(b)])
    _click(ui.tasks.top.start_button)
    ui.run_to_the_end()

    _click(ui.tasks.queue.cards()[0].remove)
    process_events()
    assert states(ui.controller) == [("b", "done")]

    ui.tasks.select(ui.controller.entries[0].id)
    process_events()
    _click(ui.tasks.detail.finished.remove_button)
    process_events()

    assert ui.controller.entries == []
    assert os.listdir(a) and os.listdir(b)  # nothing on disk was touched


def test_clear_empties_the_queue_and_is_off_when_nothing_can_go(
    opened, fake_7z, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    ui = opened()
    clear = ui.tasks.clear_button
    assert not clear.isEnabled()

    ui.add([str(a)])
    _click(ui.tasks.top.start_button)
    ui.run_to_the_end()
    ui.add([str(b)])
    assert clear.isEnabled()

    _click(clear)
    process_events()

    assert ui.controller.entries == []
    assert not clear.isEnabled()


# ------------------------------
# The overview of a waiting entry
# ------------------------------


def test_a_waiting_entry_shows_what_is_in_its_folder_and_what_will_happen(
    opened, tmp_path
):
    root = tmp_path / "Downloads"
    root.mkdir()
    (root / "photos.7z").write_bytes(b"x" * 300)
    for number in (1, 2):
        (root / f"movie.part{number}.rar").write_bytes(b"x" * 1000)
    (root / "readme.txt").write_bytes(b"x")
    before = sorted(os.listdir(root))
    ui = opened()

    ui.add([str(root)])
    waiting = ui.tasks.detail.waiting
    process_until(lambda: not waiting.looking.isVisible())

    assert waiting.summary.text() == ("Archives: 2 (multipart sets: 1), 2.2 KB in all")
    assert (
        waiting.others.text()
        == "Other files: 1 (not archives by name; checked at Start)"
    )
    assert waiting.row_names() == ["movie.part1.rar", "photos.7z"]
    assert waiting.passwords.text() == (
        "Passwords: none yet; a locked archive asks for one."
    )
    assert waiting.originals.text().startswith("Originals: moved to the recycle bin")
    assert sorted(os.listdir(root)) == before  # looking changed nothing


# ------------------------------
# Quick-open auto-start and auto-close
# ------------------------------


def test_quick_open_through_window_auto_extracts_and_closes_when_clean(
    fake_7z, tmp_path
):
    application()
    root = make_root(fake_7z, tmp_path, "quick")
    threads = QtThreads()
    controller = Controller(
        threads=threads,
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    window = MainWindow(controller, Recorder().services())
    window.show()
    process_events()
    try:
        window.open_external_paths([str(root / "quick.7z")], launched=True)
        process_until(lambda: window.is_exiting())
        assert threads.join(TIMEOUT) is True
        assert states(controller) == [("quick", "done")]
        assert not window.isVisible()
    finally:
        if controller.batch_view().state is not BatchState.IDLE:
            controller.cancel()
            process_until(lambda: controller.batch_view().state is BatchState.IDLE)
        threads.join(TIMEOUT)
        window.close()
        window.deleteLater()
        process_events()
        ev.set_sink(None)


def test_quick_open_through_window_stays_open_when_archive_is_unresolved(
    locked, tmp_path
):
    application()
    root = _locked_root(locked, tmp_path, "locked")
    threads = QtThreads()
    controller = Controller(
        threads=threads,
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    window = MainWindow(controller, Recorder().services())
    window.show()
    process_events()
    try:
        window.open_external_paths([str(root / "locked.7z")], launched=True)
        process_until(lambda: window.question() is not None)
        _click(window.question().skip_button)
        process_until(lambda: controller.batch_view().state is BatchState.IDLE)
        assert threads.join(TIMEOUT) is True
        process_events()
        assert states(controller) == [("locked", "done_unresolved")]
        assert not window.is_exiting()
        assert window.isVisible()
    finally:
        if controller.batch_view().state is not BatchState.IDLE:
            controller.cancel()
            process_until(lambda: controller.batch_view().state is BatchState.IDLE)
        threads.join(TIMEOUT)
        window.close()
        window.deleteLater()
        process_events()
        ev.set_sink(None)


def test_switching_pages_during_quick_open_disarms_auto_close_and_keeps_edits(
    locked, tmp_path
):
    """Switching to another page (such as Rename rules with unsaved edits)
    mid quick-open disarms automatic close so completion never discards edits."""
    application()
    root = _locked_root(locked, tmp_path, "quick", "open")
    threads = QtThreads()
    controller = Controller(
        threads=threads,
        auto_extract_on_open=lambda: True,
        auto_close_after_extract=lambda: True,
    )
    window = MainWindow(controller, Recorder().services())

    class _UnsavedPage(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.guard = True
            self.calls: list[object] = []

        def before_leave(self, proceed) -> bool:
            if not self.guard:
                return True
            self.calls.append(proceed)
            return False

    unsaved_page = _UnsavedPage()
    window.add_page("Rules", unsaved_page, 20)
    window.show()
    process_events()
    try:
        window.open_external_paths([str(root / "quick.7z")], launched=True)
        process_until(lambda: window.question() is not None)
        # Switch away to another page while extraction is running.
        window.show_page(unsaved_page)
        process_events()
        # Answer the password so extraction completes cleanly.
        dialog = window.question()
        assert dialog is not None
        dialog.field.setText("open")
        _click(dialog.use_button)
        process_until(lambda: controller.batch_view().state is BatchState.IDLE)
        assert threads.join(TIMEOUT) is True
        process_events()

        assert states(controller) == [("quick", "done")]
        assert not window.is_exiting()
        assert window.isVisible()
        assert window.pages.currentWidget() is unsaved_page
        assert unsaved_page.calls == []
    finally:
        if controller.batch_view().state is not BatchState.IDLE:
            controller.cancel()
            process_until(lambda: controller.batch_view().state is BatchState.IDLE)
        threads.join(TIMEOUT)
        unsaved_page.guard = False
        window.close()
        window.deleteLater()
        process_events()
        ev.set_sink(None)
