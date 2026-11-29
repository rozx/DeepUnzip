"""The Rename rules page on the offscreen platform. Skipped without PySide6.

The page holds no decision (tests/test_gui_rule_editor.py has those), so
these tests only check that it shows the editor's view model and passes on
what is pressed and typed. "Try a file" runs on the real background thread;
no test opens a system dialog, and none depends on timing.
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtGui import QFontInfo  # noqa: E402
from PySide6.QtWidgets import QLabel, QWidget  # noqa: E402

import deepunzip  # noqa: E402
from deepunzip.gui import theme  # noqa: E402
from deepunzip.gui.bridge import QtBackground  # noqa: E402
from deepunzip.gui.controller import Controller  # noqa: E402
from deepunzip.gui.rule_editor import RuleEditor  # noqa: E402
from deepunzip.gui.views import rail as rail_module  # noqa: E402
from deepunzip.gui.views.main_window import MainWindow  # noqa: E402
from deepunzip.gui.views.rules_page import RulesPage, add_rules_page  # noqa: E402
from deepunzip.modules import cloak_rule_store as store  # noqa: E402
from deepunzip.modules import i18n  # noqa: E402
from deepunzip.modules import utils  # noqa: E402

from qt_support import (  # noqa: E402
    Recorder,
    application,
    process_events,
    process_until,
)


def _rule(**changes):
    rule = {
        "name": "boxed",
        "filename_pattern": r"^(.+)\.boxed$",
        "ext_pattern": "",
        "priority": 50,
        "matching_type": "filename",
        "type": "7z",
        "enabled": True,
    }
    rule.update(changes)
    return rule


def _user_file(program_dir) -> Path:
    return program_dir / "cloaked_file_rules.json"


class Opened:
    """A window with the Rename rules page, shown."""

    def __init__(self, recorder=None, editor=None):
        self.recorder = recorder or Recorder()
        services = self.recorder.services()
        self.window = MainWindow(Controller(), services)
        self.page = add_rules_page(self.window, services, editor)
        # By its text: other pages may stand in the rail as well.
        self.button = next(
            button
            for button in self.window.rail.page_buttons()
            if button.text() == i18n.t("gui.nav.rules")
        )
        self.window.show()
        self.window.show_page(self.page)
        process_events()

    @property
    def editor(self):
        return self.page.editor

    def card(self, name):
        return next(c for c in self.page.list.cards() if c.name.full_text() == name)

    def close(self):
        self.window.close()
        self.window.deleteLater()
        process_events()


@pytest.fixture
def opened():
    application()
    windows = []

    def open_window(recorder=None, editor=None):
        windows.append(Opened(recorder, editor))
        return windows[-1]

    yield open_window
    for window in windows:
        window.close()


@pytest.fixture
def recycled(monkeypatch):
    """The recycle bin: what was moved there (never the real one)."""
    moved = []

    def recycle(path):
        moved.append(Path(path))
        Path(path).unlink()

    monkeypatch.setattr(store, "send2trash", recycle)
    return moved


def _click(widget):
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton)
    process_events()


def _type(edit, text):
    """Replace what a field holds, key by key, as the user does."""
    edit.setFocus()
    edit.selectAll()
    QTest.keyClick(edit, Qt.Key.Key_Backspace)
    QTest.keyClicks(edit, text)
    process_events()


def _plain(text):
    return text.replace(chr(0x200B), "")


# ------------------------------
# The page in the window
# ------------------------------


def test_page_stands_in_the_rail_at_its_order(opened):
    ui = opened()
    ui.window.add_page("Settings", QLabel("s"), rail_module.ORDER_SETTINGS)
    ui.window.add_page("Passwords", QLabel("p"), rail_module.ORDER_PASSWORDS)

    titles = [button.text() for button in ui.window.rail.page_buttons()]

    assert titles[0] == "Tasks"
    assert (
        titles.index("Passwords")
        < titles.index("Rename rules")
        < titles.index("Settings")
    )
    assert ui.window.pages.currentWidget() is ui.page and ui.button.isChecked()


def test_built_in_rules_are_listed_with_switch_name_type_and_priority(opened):
    ui = opened()

    cards = ui.page.list.cards()

    assert len(cards) == 8
    assert cards[0].name.full_text() == "cloaked_7z_multipart"
    assert cards[0].detail.text() == "7z · priority 100"
    assert cards[0].switch.isChecked()
    assert cards[0].property("selected") is True
    assert cards[1].property("selected") is False
    assert cards[-1].name.full_text() == "cloaked_extensionless_direct_digits"
    assert ui.page.source.text() == "The built-in rules are in effect."
    assert "from now on" in ui.page.applies.text()
    assert not ui.page.save_button.isEnabled()
    assert not ui.page.restore_button.isEnabled()
    assert not ui.page.unsaved.isVisible()
    for notice in (ui.page.file_notice, ui.page.changed_notice, ui.page.error_notice):
        assert not notice.isVisible()


def test_clicking_a_rule_shows_its_fields(opened):
    ui = opened()

    _click(ui.card("cloaked_rar_multipart"))

    form = ui.page.form
    assert ui.card("cloaked_rar_multipart").property("selected") is True
    assert form.name.edit.text() == "cloaked_rar_multipart"
    assert form.name.label.text() == "Name" and form.name.key.full_text() == "name"
    assert form.priority.edit.text() == "100" and form.type.edit.text() == "rar"
    assert form.filename_pattern.edit.text() == r"^(.+)\.rar.+$"
    assert form.ext_pattern.edit.text() == r"^(r\d{2})$"
    assert "the part before the last dot" in form.filename_pattern.help.text()
    assert form.filename_pattern.key.full_text() == "filename_pattern"
    assert form.matching["both"].isChecked() and form.switch.isChecked()
    assert not form.hint.isVisible()
    assert not ui.page.save_button.isEnabled()  # looking is not editing


def test_typing_a_pattern_that_does_not_compile_shows_the_problem_at_the_field(
    opened, program_dir
):
    ui = opened()
    field = ui.page.form.filename_pattern

    _type(field.edit, "^(.+")

    # The field is not written again while it is typed in.
    assert field.edit.text() == "^(.+" and field.edit.cursorPosition() == 4
    assert "not a valid regular expression" in field.problems.text()
    assert field.problems.isVisible() and field.edit.property("invalid") is True
    assert not ui.page.form.ext_pattern.problems.isVisible()
    assert not ui.page.save_button.isEnabled()
    assert ui.page.problem.text() == "1 rule has a problem. Fix it to save."
    assert ui.page.list.cards()[0].property("invalid") is True
    assert ui.page.unsaved.isVisible()

    _type(field.edit, "^(.+)$")
    assert not field.problems.isVisible() and field.edit.property("invalid") is False
    assert ui.page.save_button.isEnabled() and not ui.page.problem.isVisible()
    assert not _user_file(program_dir).exists()  # typing saves nothing


def test_typing_a_priority_moves_the_rule_and_keeps_the_field(opened):
    ui = opened()
    _click(ui.card("generic_cloaked_multipart"))
    edit = ui.page.form.priority.edit

    _type(edit, "97")

    assert edit.text() == "97" and edit.cursorPosition() == 2
    names = [card.name.full_text() for card in ui.page.list.cards()]
    assert names[3] == "generic_cloaked_multipart"
    assert ui.card("generic_cloaked_multipart").detail.text() == "7z · priority 97"
    assert ui.card("generic_cloaked_multipart").property("selected") is True

    _type(edit, "soon")
    assert "whole number" in ui.page.form.priority.problems.text()
    assert not ui.page.save_button.isEnabled()


def _widest(widget, count=6):
    """The visible parts of `widget` that need the most width, with their
    text and font: what a failure on another system has to tell."""
    found = []
    for child in widget.findChildren(QWidget):
        if not child.isVisible():
            continue
        text = getattr(child, "text", None)
        text = text() if callable(text) else ""
        found.append(
            (
                child.minimumSizeHint().width(),
                type(child).__name__,
                str(text)[:40],
                QFontInfo(child.font()).family(),
            )
        )
    return sorted(found, reverse=True)[:count]


def test_form_fits_the_smallest_window(opened):
    ui = opened()
    ui.window.resize(*theme.WINDOW_MINIMUM)
    process_events()
    area = ui.page.form.area

    # Nothing is cut off at the side: there is no horizontal scrolling.
    widest = _widest(area.widget())
    assert area.widget().width() <= area.viewport().width(), widest
    assert area.horizontalScrollBar().maximum() == 0, widest


def test_matching_type_decides_which_pattern_fields_are_open(opened):
    ui = opened()
    form = ui.page.form

    _click(form.matching["filename"])

    assert ui.editor.rules()[0]["matching_type"] == "filename"
    assert form.matching["filename"].isChecked()
    assert form.filename_pattern.edit.isEnabled()
    assert not form.ext_pattern.edit.isEnabled()
    assert form.ext_pattern.help.text() == "Not used with this way of matching."
    assert "the whole file name" in form.filename_pattern.help.text()

    _click(form.matching["ext"])
    assert not form.filename_pattern.edit.isEnabled()
    assert form.ext_pattern.edit.isEnabled()
    assert form.hint.isVisible()  # only `^(\d{3})$` is used now: a broad rule
    assert "not undone" in form.hint.text()


def test_switch_in_the_list_and_save_write_the_rules_file(opened, program_dir):
    ui = opened()
    generic = ui.card("generic_cloaked_multipart")

    _click(generic.switch)

    assert not generic.switch.isChecked()
    assert ui.page.save_button.isEnabled() and ui.page.unsaved.isVisible()
    assert not _user_file(program_dir).exists()

    _click(ui.page.save_button)

    saved = json.loads(_user_file(program_dir).read_text(encoding="utf-8"))["rules"]
    assert [rule["enabled"] for rule in saved].count(False) == 1
    assert not ui.page.save_button.isEnabled() and not ui.page.unsaved.isVisible()
    assert ui.page.restore_button.isEnabled()
    assert _plain(ui.page.source.text()) == (
        f"Your rules file is in effect: {_user_file(program_dir)}"
    )


def test_switch_of_the_form_and_the_one_in_the_list_are_the_same_rule(opened):
    ui = opened()

    _click(ui.page.form.switch)

    assert not ui.page.form.switch.isChecked()
    assert not ui.page.list.cards()[0].switch.isChecked()
    assert ui.editor.rules()[0]["enabled"] is False


def test_new_and_delete(opened):
    ui = opened()

    _click(ui.page.new_button)

    cards = ui.page.list.cards()
    assert len(cards) == 9 and cards[0].name.full_text() == "new_rule"
    assert cards[0].property("selected") is True and not cards[0].switch.isChecked()
    assert ui.page.form.name.edit.text() == "new_rule"

    _click(ui.page.form.delete_button)
    assert len(ui.page.list.cards()) == 8
    assert ui.page.form.name.edit.text() == "cloaked_7z_multipart"
    assert not ui.page.save_button.isEnabled()  # back to what was loaded


def test_list_without_a_rule_says_so(opened, program_dir):
    store.save([])
    ui = opened()

    assert ui.page.list.cards() == []
    assert ui.page.detail.currentWidget() is ui.page.empty
    assert ui.page.empty.text().startswith("This list has no rule.")

    _click(ui.page.new_button)
    assert ui.page.detail.currentWidget() is not ui.page.empty


def test_save_that_fails_shows_the_error_and_keeps_what_was_typed(
    monkeypatch, opened, program_dir
):
    ui = opened()
    _type(ui.page.form.type.edit, "zip")

    def refuse(source, target):
        raise PermissionError(13, "Permission denied", str(target))

    monkeypatch.setattr(utils.os, "replace", refuse)
    _click(ui.page.save_button)

    assert ui.page.error_notice.isVisible()
    assert "Permission denied" in ui.page.error_text.text()
    assert ui.page.form.type.edit.text() == "zip"
    assert ui.page.save_button.isEnabled() and ui.page.unsaved.isVisible()


# ------------------------------
# Restore, the note, an invalid file
# ------------------------------


def test_restore_asks_and_only_the_confirmation_restores(opened, program_dir, recycled):
    store.save([_rule()])
    ui = opened()
    assert [card.name.full_text() for card in ui.page.list.cards()] == ["boxed"]

    _click(ui.page.restore_button)

    dialog = ui.page.dialog()
    assert dialog is not None and dialog.isVisible()
    assert dialog.title.text() == "Restore the built-in rules?"
    assert "recycle bin" in dialog.text.text()
    assert recycled == []

    _click(dialog.stay_button)
    assert ui.page.dialog() is None and _user_file(program_dir).exists()

    _click(ui.page.restore_button)
    _click(ui.page.dialog().confirm_button)

    assert ui.page.dialog() is None
    assert recycled == [_user_file(program_dir)]
    assert len(ui.page.list.cards()) == 8
    assert ui.page.source.text() == "The built-in rules are in effect."


def test_closing_the_question_restores_nothing(opened, program_dir, recycled):
    store.save([_rule()])
    ui = opened()
    _click(ui.page.restore_button)

    ui.page.dialog().reject()  # Escape, or the close button
    process_events()

    assert ui.page.dialog() is None and ui.editor.view().question is None
    assert recycled == []


def test_note_that_the_built_in_rules_changed_goes_with_keep(
    monkeypatch, opened, program_dir, tmp_path
):
    store.save([_rule()])
    newer = tmp_path / "newer_built_in_rules.json"
    rules = store.builtin_rules() + [_rule(name="added_by_an_upgrade")]
    newer.write_text(json.dumps({"rules": rules}), encoding="utf-8")
    monkeypatch.setattr(store, "builtin_rules_path", lambda: str(newer))
    ui = opened()

    assert ui.page.changed_notice.isVisible()
    assert ui.page.changed_text.text().startswith(
        "The built-in rules have changed since this list was saved."
    )
    assert ui.page.keep_button.isEnabled() and ui.page.changed_restore.isEnabled()

    _click(ui.page.keep_button)

    assert not ui.page.changed_notice.isVisible()
    assert store.state() == store.STATE_CURRENT


def test_invalid_user_file_is_reported_with_the_offer_to_restore(
    opened, program_dir, recycled
):
    _user_file(program_dir).write_bytes(b"{not json")
    ui = opened()

    assert ui.page.file_notice.isVisible()
    assert "the file is not valid JSON" in ui.page.file_text.text()
    assert len(ui.page.list.cards()) == 8  # the built-in rules, as working copy
    assert _user_file(program_dir).read_bytes() == b"{not json"

    _click(ui.page.file_restore)
    _click(ui.page.dialog().confirm_button)

    assert not ui.page.file_notice.isVisible()
    assert recycled == [_user_file(program_dir)]


# ------------------------------
# Try a file
# ------------------------------


def test_try_a_file_shows_the_new_name_and_the_rule(opened, program_dir, tmp_path):
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    recorder = Recorder(files=[str(volume)])
    ui = opened(recorder)
    trial = ui.page.trial
    assert ".7z, .rar or .zip" in trial.explanation.text()
    assert not trial.again_button.isEnabled()

    _click(trial.choose_button)
    process_until(lambda: ui.editor.view().trial.outcome != "")

    assert recorder.asked == [("files", "Choose a file to try the rules on")]
    assert trial.headline.text() == (
        "Concert.7z.001删除 would be renamed to Concert.7z.001"
    )
    assert trial.detail.text() == (
        "The rule cloaked_multipart_ext_digits_with_suffix decides it."
    )
    assert trial.path.full_text() == str(volume)
    assert trial.again_button.isEnabled()
    decided = ui.card("cloaked_multipart_ext_digits_with_suffix")
    assert decided.property("selected") is True
    assert sorted(path.name for path in tmp_path.iterdir()) == ["Concert.7z.001删除"]


def test_try_runs_off_the_interface_thread(opened, monkeypatch, tmp_path):
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    threads = []
    preview = store.preview_file

    def recorded(path, rules=None):
        threads.append(threading.get_ident())
        return preview(path, rules)

    monkeypatch.setattr(store, "preview_file", recorded)
    ui = opened(Recorder(files=[str(volume)]))

    _click(ui.page.trial.choose_button)
    process_until(lambda: ui.editor.view().trial.outcome != "")

    assert len(threads) == 1 and threads[0] != threading.get_ident()


def test_try_without_choosing_a_file_does_nothing(opened):
    ui = opened(Recorder(files=[]))

    _click(ui.page.trial.choose_button)

    assert ui.editor.view().trial.path == ""
    assert not ui.page.trial.headline.isVisible()


def test_try_shows_the_problems_while_the_rules_are_not_valid(opened, tmp_path):
    volume = tmp_path / "Concert.7z.001删除"
    volume.write_bytes(b"volume")
    ui = opened(Recorder(files=[str(volume)]))
    _type(ui.page.form.filename_pattern.edit, "^(.+")

    _click(ui.page.trial.choose_button)

    trial = ui.page.trial
    assert trial.headline.text() == (
        "The rules have problems, so Concert.7z.001删除 was not tried:"
    )
    (problem,) = trial.problems.texts()
    assert "not a valid regular expression" in problem

    _type(ui.page.form.filename_pattern.edit, r"^(.+)\.7z.+$")
    assert not trial.headline.isVisible()  # the answer was about other rules
    _click(trial.again_button)
    process_until(lambda: ui.editor.view().trial.outcome != "")
    assert "would be renamed to Concert.7z.001" in trial.headline.text()


# ------------------------------
# Leaving the page
# ------------------------------


def test_page_without_edits_is_left_at_once(opened):
    ui = opened()

    _click(ui.window.rail.tasks)

    assert ui.window.pages.currentWidget() is ui.window.tasks
    assert ui.page.dialog() is None


def test_leaving_with_unsaved_edits_asks_and_keep_editing_stays(opened, program_dir):
    ui = opened()
    _click(ui.page.form.switch)

    _click(ui.window.rail.tasks)

    dialog = ui.page.dialog()
    assert dialog is not None and dialog.isVisible()
    assert dialog.title.text() == "Save the changes to the rules?"
    assert dialog.save_button.isEnabled()
    assert ui.window.pages.currentWidget() is ui.page
    assert ui.button.isChecked() and not ui.window.rail.tasks.isChecked()

    _click(dialog.stay_button)

    assert ui.page.dialog() is None
    assert ui.window.pages.currentWidget() is ui.page and ui.button.isChecked()
    assert ui.editor.view().dirty and not _user_file(program_dir).exists()


def test_leaving_with_save_saves_and_leaves(opened, program_dir):
    ui = opened()
    _click(ui.page.form.switch)
    _click(ui.window.rail.tasks)

    _click(ui.page.dialog().save_button)

    assert ui.window.pages.currentWidget() is ui.window.tasks
    assert ui.window.rail.tasks.isChecked() and ui.page.dialog() is None
    saved = json.loads(_user_file(program_dir).read_text(encoding="utf-8"))["rules"]
    assert saved[0]["enabled"] is False


def test_leaving_with_discard_takes_the_edits_back_and_leaves(opened, program_dir):
    ui = opened()
    _click(ui.page.form.delete_button)
    _click(ui.window.rail.tasks)

    _click(ui.page.dialog().discard_button)

    assert ui.window.pages.currentWidget() is ui.window.tasks
    assert not _user_file(program_dir).exists()
    assert len(ui.editor.view().rows) == 8 and not ui.editor.view().dirty


def test_leaving_with_rules_that_cannot_be_saved_offers_no_save(opened):
    ui = opened()
    _type(ui.page.form.filename_pattern.edit, "^(.+")

    _click(ui.window.rail.tasks)

    dialog = ui.page.dialog()
    assert not dialog.save_button.isEnabled()
    assert "problems" in dialog.text.text()
    assert ui.window.pages.currentWidget() is ui.page


def test_save_that_fails_on_leaving_keeps_the_page(monkeypatch, opened):
    ui = opened()
    _click(ui.page.form.switch)
    _click(ui.window.rail.tasks)
    monkeypatch.setattr(
        utils.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("read-only"))
    )

    _click(ui.page.dialog().save_button)

    assert ui.window.pages.currentWidget() is ui.page and ui.button.isChecked()
    assert ui.page.dialog() is None
    assert "read-only" in ui.page.error_text.text()


def test_closing_the_window_with_unsaved_edits_asks_first(opened, program_dir):
    ui = opened()
    _click(ui.page.form.switch)

    ui.window.close()
    process_events()

    dialog = ui.page.dialog()
    assert ui.window.isVisible()
    assert dialog is not None and dialog.isVisible()

    _click(dialog.stay_button)

    assert ui.window.isVisible() and ui.editor.view().dirty
    assert not _user_file(program_dir).exists()


def test_closing_the_window_with_save_saves_and_closes(opened, program_dir):
    ui = opened()
    _click(ui.page.form.switch)
    ui.window.close()
    process_events()

    _click(ui.page.dialog().save_button)

    assert not ui.window.isVisible()
    saved = json.loads(_user_file(program_dir).read_text(encoding="utf-8"))["rules"]
    assert saved[0]["enabled"] is False


def test_closing_the_window_with_discard_closes_without_saving(opened, program_dir):
    ui = opened()
    _click(ui.page.form.switch)
    ui.window.close()
    process_events()

    _click(ui.page.dialog().discard_button)

    assert not ui.window.isVisible()
    assert not _user_file(program_dir).exists()


def test_closing_the_window_without_unsaved_edits_asks_nothing(opened):
    ui = opened()

    ui.window.close()
    process_events()

    assert not ui.window.isVisible() and ui.page.dialog() is None


def test_page_that_is_shown_again_reads_the_rules_file(opened, program_dir):
    ui = opened()
    _click(ui.window.rail.tasks)
    store.save([_rule()])

    _click(ui.button)

    assert ui.window.pages.currentWidget() is ui.page
    assert [card.name.full_text() for card in ui.page.list.cards()] == ["boxed"]


# ------------------------------
# The window's hook: a page is asked before it is left
# ------------------------------


class _Asking(QWidget):
    """A page that does not let itself be left until the test says so."""

    def __init__(self):
        super().__init__()
        self.may_leave = False
        self.proceed = None

    def before_leave(self, proceed):
        if self.may_leave:
            return True
        self.proceed = proceed
        return False


def test_window_asks_the_page_that_is_shown_before_a_button_leaves_it():
    application()
    window = MainWindow(Controller(), Recorder().services())
    asking, plain = _Asking(), QLabel("plain")
    asking_button = window.add_page("Asking", asking, rail_module.ORDER_RULES)
    plain_button = window.add_page("Plain", plain, rail_module.ORDER_SETTINGS)
    window.show()
    try:
        _click(asking_button)  # Tasks has no such method: it is left at once
        assert window.pages.currentWidget() is asking

        _click(plain_button)
        assert window.pages.currentWidget() is asking
        assert asking_button.isChecked() and not plain_button.isChecked()
        assert asking.proceed is not None

        _click(asking_button)  # the page that is shown is not asked about itself
        assert window.pages.currentWidget() is asking

        asking.may_leave = True
        asking.proceed()  # the page says it may be left now
        process_events()
        assert window.pages.currentWidget() is plain and plain_button.isChecked()

        _click(asking_button)
        asking.may_leave = False
        window.show_page(plain)  # from code: nobody is asked
        assert window.pages.currentWidget() is plain and plain_button.isChecked()
    finally:
        window.close()
        window.deleteLater()
        process_events()


# ------------------------------
# The background, the language, the program
# ------------------------------


def test_background_runs_the_job_on_another_thread_and_answers_on_this_one():
    application()
    background = QtBackground()
    seen = {}

    def job():
        seen["job"] = threading.get_ident()
        return "answer"

    def done(result):
        seen["done"] = (threading.get_ident(), result)

    background.run(job, done)
    assert "done" not in seen  # never inside `run`: it comes through the event loop
    process_until(lambda: "done" in seen)

    assert seen["done"] == (threading.get_ident(), "answer")
    assert seen["job"] != threading.get_ident()


def test_background_delivers_every_answer_in_the_order_they_finished():
    application()
    background = QtBackground()
    answers = []

    for number in range(5):
        background.run(lambda number=number: number, answers.append)
    process_until(lambda: len(answers) == 5)

    assert sorted(answers) == [0, 1, 2, 3, 4]


def test_every_label_of_the_page_is_in_the_language_of_the_run(opened, tmp_path):
    i18n.set_language("zh")
    ui = opened()

    assert ui.button.text() == "改名规则"
    assert ui.page.save_button.text() == "保存"
    assert ui.page.restore_button.text() == "恢复内置规则"
    assert ui.page.new_button.text() == "新建规则"
    assert ui.page.source.text() == "当前使用内置规则。"
    assert ui.page.list.cards()[0].detail.text() == "7z · 优先级 100"
    assert ui.page.form.name.label.text() == "名称"
    assert ui.page.form.matching["filename"].text() == "整个文件名"
    assert ui.page.trial.choose_button.text() == "选择文件…"


def test_page_never_reads_a_file_name_as_markup(opened, tmp_path):
    # Markup to a label, and a legal file name on every system.
    odd = tmp_path / "&lt;b&gt;odd &amp; co.7z.001x"
    odd.write_bytes(b"volume")
    ui = opened(Recorder(files=[str(odd)]))

    _click(ui.page.trial.choose_button)
    process_until(lambda: ui.editor.view().trial.outcome != "")

    for label in (ui.page.trial.headline, ui.page.trial.detail, ui.page.source):
        assert label.textFormat() == Qt.TextFormat.PlainText
    assert "&lt;b&gt;odd &amp; co.7z.001x" in ui.page.trial.headline.text()


def test_page_gets_an_editor_of_its_own_when_none_is_given(opened):
    ui = opened()

    assert isinstance(ui.page, RulesPage) and isinstance(ui.editor, RuleEditor)


def test_the_program_has_the_page_after_tasks(tmp_path):
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from deepunzip.modules import program_folder\n"
        "program_folder.program_folder = lambda: Path(sys.argv[1])\n"
        "from deepunzip.gui import app\n"
        "from deepunzip.gui.views import application, main_window\n"
        "def no_event_loop(self):\n"
        "    windows = [w for w in self.topLevelWidgets()\n"
        "               if isinstance(w, main_window.MainWindow)]\n"
        "    for button in windows[0].rail.page_buttons():\n"
        "        print(button.text())\n"
        "    return 0\n"
        "application.Application.exec = no_event_loop\n"
        "sys.exit(app.main([]))\n"
    )
    environment = dict(os.environ, QT_QPA_PLATFORM="offscreen", DEEPUNZIP_LANG="en")

    done = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        env=environment,
        cwd=os.path.dirname(os.path.dirname(os.path.abspath(deepunzip.__file__))),
    )

    assert done.returncode == 0, done.stderr
    titles = done.stdout.splitlines()
    assert titles[0] == "Tasks" and "Rename rules" in titles
    assert os.listdir(tmp_path) == []  # opening the program writes no rules file
