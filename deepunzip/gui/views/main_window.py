"""
The main window: the rail, the pages, drag and drop, the engine's questions
as dialogs, and closing.
主窗口：导航栏、页面、拖放、以对话框显示的引擎询问，以及关闭。
"""

from typing import Callable, Optional, Sequence

from PySide6.QtCore import QEvent, QMimeData
from PySide6.QtGui import (
    QCloseEvent,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QPushButton,
    QApplication,
    QStackedWidget,
    QWidget,
)

from deepunzip.gui import theme
from deepunzip.gui import view_model as vm
from deepunzip.gui.controller import Controller
from deepunzip.gui.password_books import BookEditors
from deepunzip.gui.views.dialogs import (
    CloseDialog,
    PasswordDialog,
    Question,
    RecoveryDialog,
)
from deepunzip.gui.views.password_views import GlobalPasswordsPage
from deepunzip.gui.views.rail import ORDER_PASSWORDS, Rail
from deepunzip.gui.views.services import Services, system_services
from deepunzip.gui.views.tasks_page import TasksPage
from deepunzip.modules.i18n import t


def _local_paths(mime: QMimeData) -> list[str]:
    """The folders and files of a drop; nothing for text or web addresses."""
    if not mime.hasUrls():
        return []
    return [str(url.toLocalFile()) for url in mime.urls() if url.isLocalFile()]


class MainWindow(QMainWindow):
    def __init__(
        self, controller: Controller, services: Optional[Services] = None
    ) -> None:
        super().__init__()
        self._controller = controller
        self._services = services or system_services()
        self._question: Optional[Question] = None
        self._close_dialog: Optional[CloseDialog] = None
        # The user confirmed closing; the batch is being cancelled.
        self._exit_confirmed = False
        self._may_close = False
        self._had_activity = False

        self.setWindowTitle(t("product"))
        self.resize(*theme.WINDOW_SIZE)
        self.setMinimumSize(*theme.WINDOW_MINIMUM)
        self.setAcceptDrops(True)

        central = QWidget()
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.rail = Rail(self._services.open_url)
        row.addWidget(self.rail)
        # Tasks is the first page; other pages are added with `add_page`.
        self.pages = QStackedWidget()
        self._page_buttons: dict[QWidget, QPushButton] = {}
        self.tasks = TasksPage(controller, self._services)
        self._register_page(self.rail.tasks, self.tasks)
        # Password books: the global page, and the folder tab of an entry.
        self.book_editors = BookEditors(controller)
        self.passwords = GlobalPasswordsPage(self.book_editors)
        self.add_page(
            t("gui.nav.passwords"), self.passwords, ORDER_PASSWORDS, "passwords"
        )
        self.tasks.entry_tabs.passwords.bind(
            self.book_editors, lambda: self.show_page(self.passwords)
        )
        row.addWidget(self.pages, 1)
        self.setCentralWidget(central)

        controller.subscribe(self._on_change)
        self._sync_question()
        self._sync_title()

    # ---------- pages ----------

    def add_page(
        self, title: str, page: QWidget, order: int, icon: Optional[str] = None
    ) -> QPushButton:
        """Add a page with its button in the rail (see `rail.ORDER_*` for
        `order`, `pixel_icons.GRIDS` for `icon`); returns the button."""
        button = self.rail.add_page(title, order, icon)
        self._register_page(button, page)
        return button

    def show_page(self, page: QWidget) -> None:
        """Switch to a page that was added, as its button does."""
        if page is not self.tasks:
            self._had_activity = True
            self._controller.disarm_auto_close()
        self.pages.setCurrentWidget(page)
        self._page_buttons[page].setChecked(True)
        on_shown = getattr(page, "on_activated", None)
        if on_shown is not None:
            on_shown()

    def _register_page(self, button: QPushButton, page: QWidget) -> None:
        self.pages.addWidget(page)
        self._page_buttons[page] = button
        button.clicked.connect(lambda: self._leave_for(page))

    def _leave_for(self, page: QWidget) -> None:
        """A page button was pressed. The page that is shown is asked first
        if it has a method `before_leave(proceed)`: when that returns False
        the page stays, and calls `proceed` once it may be left."""
        current = self.pages.currentWidget()
        ask = getattr(current, "before_leave", None)
        if current is not None and current is not page and ask is not None:
            if not ask(lambda: self.show_page(page)):
                # The press has checked the other page's button.
                self._page_buttons[current].setChecked(True)
                return
        self.show_page(page)

    # ---------- paths into the queue ----------

    def add_paths(self, paths: Sequence[str]) -> None:
        """Queue folders and files manually. Nothing starts."""
        self._had_activity = True
        self.tasks.add_paths(paths)

    def open_external_paths(
        self, paths: Sequence[str], *, launched: bool = False
    ) -> None:
        """Queue folders and files opened from the OS, starting automatically
        when that setting is enabled."""
        self._had_activity = True
        if self.pages.currentWidget() is not self.tasks:
            self._leave_for(self.tasks)
        self.tasks.open_external_paths(paths, launched=launched)

    def has_activity(self) -> bool:
        """True once the window has queued paths or switched away from Tasks."""
        return self._had_activity or bool(self._controller.entries)

    def is_exiting(self) -> bool:
        """True once the window has been told to close immediately."""
        return self._may_close

    def bring_to_front(self) -> None:
        """Raise and activate the window (e.g. when a second launch forwards paths)."""
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            on_activated = getattr(self.pages.currentWidget(), "on_activated", None)
            if on_activated is not None:
                on_activated()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if _local_paths(event.mimeData()):
            self.tasks.set_dragging(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self.tasks.set_dragging(False)

    def dropEvent(self, event: QDropEvent) -> None:
        self.tasks.set_dragging(False)
        paths = _local_paths(event.mimeData())
        if paths:
            event.acceptProposedAction()
            self.add_paths(paths)

    # ---------- the controller's changes ----------

    def _on_change(self, change: vm.Change) -> None:
        if change.kind == "prompt":
            self._sync_question()
        elif change.kind == "exit":
            self._exit_now()
        elif change.kind == "attention":
            # Flashes the taskbar button (Windows) or bounces the Dock icon
            # (macOS) until the window is activated; nothing when it is.
            QApplication.alert(self)
        self._sync_title()

    def _sync_title(self) -> None:
        title = self._controller.batch_view().title
        if title != self.windowTitle():
            self.setWindowTitle(title)

    # ---------- the engine's questions ----------

    def question(self) -> Optional[Question]:
        """The dialog of the open prompt, if there is one."""
        return self._question

    def _sync_question(self) -> None:
        """Show the dialog of the controller's prompt and no other."""
        prompt = self._controller.prompt
        shown = self._question
        if shown is not None and shown.prompt is not prompt:
            self._question = None
            shown.close_settled()
            shown.deleteLater()
        if prompt is None or self._question is not None:
            return
        dialog: Question
        if isinstance(prompt, vm.PasswordPrompt):
            password = PasswordDialog(prompt, self)
            password.used.connect(
                lambda typed, destination: self._answer(
                    password,
                    lambda: self._controller.answer_password(typed, destination),
                )
            )
            password.skipped.connect(
                lambda: self._answer(password, self._controller.skip_password)
            )
            password.skipped_all.connect(
                lambda: self._answer(password, self._controller.skip_all_passwords)
            )
            dialog = password
        else:
            recovery = RecoveryDialog(prompt, self)
            recovery.answered.connect(
                lambda revert: self._answer(
                    recovery, lambda: self._controller.answer_recovery(revert)
                )
            )
            dialog = recovery
        dialog.dismissed.connect(
            lambda: self._answer(dialog, self._controller.close_prompt)
        )
        self._question = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _answer(self, dialog: Question, give: Callable[[], bool]) -> None:
        """Pass an answer on, but only to the prompt the dialog was for."""
        if self._controller.prompt is dialog.prompt:
            give()
        self._sync_question()

    # ---------- closing ----------

    def closeEvent(self, event: QCloseEvent) -> None:
        # Closing leaves the page that is shown: it is asked first, as when
        # another page's button is pressed, and closes the window itself
        # once it may be left.
        ask = getattr(self.pages.currentWidget(), "before_leave", None)
        if not self._may_close and ask is not None and not ask(self.close):
            event.ignore()
            return
        if self._may_close or self._controller.batch_view().safe_to_exit:
            event.accept()
            return
        event.ignore()
        if self._exit_confirmed:
            return  # already on its way out; the folder is being finished
        if self._close_dialog is None:
            self._close_dialog = CloseDialog(self)
            self._close_dialog.confirmed.connect(self._confirm_exit)
            self._close_dialog.finished.connect(self._forget_close_dialog)
            self._close_dialog.open()

    def close_dialog(self) -> Optional[CloseDialog]:
        return self._close_dialog

    def _forget_close_dialog(self) -> None:
        dialog, self._close_dialog = self._close_dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def _confirm_exit(self) -> None:
        self._exit_confirmed = True
        if self._controller.request_exit():
            self._exit_now()

    def _exit_now(self) -> None:
        if self._may_close:
            return
        self._may_close = True
        self.close()
