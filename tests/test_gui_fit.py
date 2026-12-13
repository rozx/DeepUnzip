"""Every button shows its whole text, in every language: in the engine's
questions, and in the task details at the window's minimum size.
Skipped without PySide6.
"""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QPushButton, QScrollArea, QWidget  # noqa: E402

import test_main  # noqa: E402
from deepunzip.gui import theme  # noqa: E402
from deepunzip.gui import view_model as vm  # noqa: E402
from deepunzip.gui.bridge import QtThreads  # noqa: E402
from deepunzip.gui.controller import Controller  # noqa: E402
from deepunzip.gui.view_model import BatchState  # noqa: E402
from deepunzip.gui.views.dialogs import (  # noqa: E402
    CloseDialog,
    PasswordDialog,
    RecoveryDialog,
)
from deepunzip.gui.views.main_window import MainWindow  # noqa: E402
from deepunzip.modules import events as ev  # noqa: E402
from deepunzip.modules import i18n  # noqa: E402

from gui_support import make_root  # noqa: E402
from qt_support import (  # noqa: E402
    TIMEOUT,
    Recorder,
    application,
    process_events,
    process_until,
)

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py


def _password_prompt():
    name = "Concert.7z.001"
    return vm.PasswordPrompt(
        1,
        "/data/Downloads",
        name,
        i18n.t("prompt.title", name=name),
        default_destination=vm.SAVE_GLOBAL,
        folder_reason=vm.FOLDER_AVAILABLE,
        folder_note="",
    )


def _recovery_prompt():
    return vm.RecoveryPrompt(
        entry_id=1,
        root="/data/Downloads",
        restored=1,
        restored_text=i18n.t("recovery.restored", count=1),
        total=1,
        pending_text=i18n.t("recovery.pending", count=1),
        renames=(("a.7z", "a.7z删除"),),
        rename_lines=(i18n.t("recovery.entry", renamed="a.7z", original="a.7z删除"),),
        more=0,
        more_text="",
        other_root="",
        other_root_text="",
        question=i18n.t("gui.recovery.ask"),
    )


def _cut_buttons(widget):
    """The visible buttons of `widget` narrower than their text needs."""
    return [
        button.text()
        for button in widget.findChildren(QPushButton)
        if button.isVisible() and button.width() < button.minimumSizeHint().width()
    ]


def _buttons_out_of_view(view):
    """The visible buttons of `view` that reach past the right edge of the
    scroll area they are in (it never scrolls sideways)."""
    (area,) = view.findChildren(QScrollArea)
    viewport = area.viewport()
    out = []
    for button in view.findChildren(QPushButton):
        if not button.isVisible():
            continue
        right = button.mapTo(viewport, button.rect().topRight()).x()
        if right >= viewport.width():
            out.append(button.text())
    return out


@pytest.mark.parametrize("language", i18n.LANGUAGES)
@pytest.mark.parametrize(
    "make",
    [
        lambda parent: PasswordDialog(_password_prompt(), parent),
        lambda parent: RecoveryDialog(_recovery_prompt(), parent),
        CloseDialog,
    ],
    ids=["password", "recovery", "close"],
)
def test_dialog_buttons_show_their_whole_text(language, make):
    application()
    i18n.set_language(language)
    parent = QWidget()
    parent.show()
    dialog = make(parent)
    dialog.show()
    process_events()
    try:
        assert _cut_buttons(dialog) == []
        assert dialog.width() >= 500  # never narrower than before
    finally:
        dialog.close()
        parent.close()
        dialog.deleteLater()
        parent.deleteLater()
        process_events()


@pytest.fixture
def small_window():
    application()
    opened = []

    def open_window():
        threads = QtThreads()
        controller = Controller(threads=threads)
        window = MainWindow(controller, Recorder().services())
        window.resize(*theme.WINDOW_MINIMUM)
        window.show()
        process_events()
        opened.append((window, controller, threads))
        return window, controller, threads

    yield open_window
    for window, controller, threads in opened:
        if controller.batch_view().state is not BatchState.IDLE:
            controller.cancel()
            process_until(lambda: controller.batch_view().state is BatchState.IDLE)
        threads.join(TIMEOUT)
        window.close()
        window.deleteLater()
        process_events()
    ev.set_sink(None)


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_task_details_fit_the_smallest_window(
    language, small_window, fake_7z, tmp_path
):
    i18n.set_language(language)
    window, controller, threads = small_window()
    root = make_root(fake_7z, tmp_path, "Downloads")
    window.add_paths([str(root)])
    process_events()
    detail = window.tasks.detail

    assert detail.currentWidget() is detail.waiting
    assert _buttons_out_of_view(detail.waiting) == []

    controller.start()
    process_until(lambda: controller.batch_view().state is BatchState.IDLE)
    assert threads.join(TIMEOUT) is True
    process_events()

    assert detail.currentWidget() is detail.finished
    assert _buttons_out_of_view(detail.finished) == []
    assert _cut_buttons(detail.finished) == []


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_settings_page_fits_the_smallest_window(language, small_window, program_dir):
    from deepunzip.gui import file_associations as fa
    from deepunzip.gui.settings import SettingsController
    from deepunzip.gui.views.settings_page import add_settings_page

    class _WinAssoc:
        platform_key = "windows"
        available = True
        system_settings_url = fa.WINDOWS_DEFAULT_APPS_URL

        def statuses(self):
            return {fmt.id: fa.STATUS_OTHER for fmt in fa.ARCHIVE_FORMATS}

        def set_defaults(self, format_ids, previous):
            return fa.AssociationOutcome(tuple(format_ids), dict(previous))

        def unset_defaults(self, format_ids, previous):
            return fa.AssociationOutcome((), dict(previous))

    i18n.set_language(language)
    window, _controller, _threads = small_window()
    settings = SettingsController(env={}, associations=_WinAssoc())
    page = add_settings_page(window, settings, Recorder().services())
    window.show_page(page)
    process_events()

    assert _buttons_out_of_view(page) == []
    assert _cut_buttons(page) == []
