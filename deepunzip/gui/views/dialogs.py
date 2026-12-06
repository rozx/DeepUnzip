"""
The dialogs: the engine's two questions, and the confirmation before the
window closes during a run.
对话框：引擎的两个询问，以及运行中关闭窗口前的确认。

The questions belong to the window but do not block it: the queue, Cancel
and the close button stay usable while one is open (design D7). Closing a
question, with its close button or Escape, is its default answer. A dialog
only reports what was pressed; the window passes it to the controller.
"""

from PySide6.QtCore import Qt, Signal, SignalInstance
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from deepunzip.gui import theme
from deepunzip.gui import view_model as vm
from deepunzip.gui.views import widgets
from deepunzip.modules.i18n import t

# A question does not block the window it belongs to. With Qt's window
# modality the window would take no input: Cancel and the close button, which
# must stay usable, would be dead. Never application-modal either.
QUESTION_MODALITY = Qt.WindowModality.NonModal
DIALOG_WIDTH = 500


class _Dialog(QDialog):
    def __init__(self, parent: QWidget, title: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(DIALOG_WIDTH)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(
            theme.MARGIN, theme.MARGIN, theme.MARGIN, theme.SPACING_LARGE
        )
        self.column.setSpacing(theme.SPACING)

    def showEvent(self, event: QShowEvent) -> None:
        # A widget given a minimum width of its own no longer takes the
        # minimum of its layout, so the buttons could be cut off. The width
        # is set once the content is in: never below DIALOG_WIDTH, and never
        # below what the content needs in the language of the run.
        needed = self.column.minimumSize().width()
        self.setMinimumWidth(max(DIALOG_WIDTH, needed))
        super().showEvent(event)

    def add_buttons(self) -> QHBoxLayout:
        self.column.addSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.column.addLayout(row)
        return row


class Question(_Dialog):
    """The dialog of one prompt of the controller."""

    # Closed without an answer: the default answer.
    dismissed = Signal()

    def __init__(self, prompt: vm.Prompt, parent: QWidget, title: str) -> None:
        super().__init__(parent, title)
        self.prompt = prompt
        self._settled = False
        self.setWindowModality(QUESTION_MODALITY)

    def settle(self) -> bool:
        """Note that the question has its answer; False if it already had."""
        if self._settled:
            return False
        self._settled = True
        return True

    def close_settled(self) -> None:
        """Close without reporting anything: the controller has the answer."""
        self._settled = True
        self.close()

    def reject(self) -> None:
        # Escape and the close button end here.
        if self.settle():
            self.dismissed.emit()
        super().reject()


class PasswordDialog(Question):
    """The engine asks for the password of one archive."""

    # The typed password, and where to save it if it works.
    used = Signal(str, str)
    skipped = Signal()
    skipped_all = Signal()

    def __init__(self, prompt: vm.PasswordPrompt, parent: QWidget) -> None:
        super().__init__(prompt, parent, t("gui.password.window"))
        self.column.addWidget(widgets.label(prompt.text, "heading", wrap=True))

        where = QGridLayout()
        where.setHorizontalSpacing(theme.SPACING)
        where.setVerticalSpacing(6)
        where.setColumnStretch(1, 1)
        self.root = widgets.ElidedLabel(prompt.root, role="path")
        self.archive = widgets.ElidedLabel(prompt.archive, role="path")
        where.addWidget(widgets.label(t("gui.password.root"), "secondary"), 0, 0)
        where.addWidget(self.root, 0, 1)
        where.addWidget(widgets.label(t("gui.password.archive"), "secondary"), 1, 0)
        where.addWidget(self.archive, 1, 1)
        self.column.addLayout(where)

        # Shown as typed, never masked (design D10).
        self.field = QLineEdit()
        self.field.setEchoMode(QLineEdit.EchoMode.Normal)
        self.field.setPlaceholderText(t("gui.password.placeholder"))
        self.field.setClearButtonEnabled(False)
        self.column.addWidget(self.field)
        self.column.addWidget(widgets.label(t("gui.password.note"), "small", wrap=True))

        self._destinations = QButtonGroup(self)
        self.save_global = QRadioButton(t("gui.password.save_global"))
        self.save_folder = QRadioButton(t("gui.password.save_folder"))
        self.save_run = QRadioButton(t("gui.password.save_run"))
        choices = QVBoxLayout()
        choices.setSpacing(0)
        for choice in (self.save_run, self.save_global, self.save_folder):
            self._destinations.addButton(choice)
            choices.addWidget(choice)
        self.column.addLayout(choices)
        # The controller decided which choices apply and why; render that.
        # "This run only" is always offered: a password can always be used
        # without saving it.
        self.save_folder.setEnabled(prompt.folder_book)
        if prompt.default_destination == vm.SAVE_RUN:
            self.save_run.setChecked(True)
        elif prompt.default_destination == vm.SAVE_FOLDER and prompt.folder_book:
            self.save_folder.setChecked(True)
        else:
            self.save_global.setChecked(True)
        self.folder_note = widgets.label(prompt.folder_note, "small", wrap=True)
        self.folder_note.setVisible(not prompt.folder_book)
        self.column.addWidget(self.folder_note)

        buttons = self.add_buttons()
        self.skip_all_button = widgets.button(
            t("gui.password.skip_all"), tip=t("gui.password.skip_all.tip")
        )
        self.skip_button = widgets.button(t("gui.password.skip"))
        self.use_button = widgets.button(t("gui.password.use"), "primary")
        self.use_button.setDefault(True)
        self.use_button.setEnabled(False)
        buttons.addWidget(self.skip_all_button)
        buttons.addWidget(self.skip_button)
        buttons.addStretch(1)
        buttons.addWidget(self.use_button)

        # Nothing typed is nothing to try: the engine tried no password first.
        self.field.textChanged.connect(
            lambda text: self.use_button.setEnabled(bool(text))
        )
        self.field.returnPressed.connect(self._use)
        self.use_button.clicked.connect(self._use)
        self.skip_button.clicked.connect(lambda: self._report(self.skipped))
        self.skip_all_button.clicked.connect(lambda: self._report(self.skipped_all))
        self.field.setFocus()

    def destination(self) -> str:
        if self.save_run.isChecked():
            return vm.SAVE_RUN
        return vm.SAVE_FOLDER if self.save_folder.isChecked() else vm.SAVE_GLOBAL

    def _use(self) -> None:
        password = str(self.field.text())
        if not password or not self.settle():
            return
        self.field.clear()  # the typed password does not stay in the dialog
        self.used.emit(password, self.destination())

    def _report(self, signal: SignalInstance) -> None:
        if self.settle():
            signal.emit()


class RecoveryDialog(Question):
    """An interrupted run left renames in the folder that is starting."""

    # True: revert the renames. False: keep the names.
    answered = Signal(bool)

    def __init__(self, prompt: vm.RecoveryPrompt, parent: QWidget) -> None:
        super().__init__(prompt, parent, t("gui.recovery.window"))
        self.column.addWidget(widgets.label(prompt.pending_text, "heading", wrap=True))
        self.root = widgets.ElidedLabel(prompt.root, role="path")
        self.column.addWidget(self.root)
        for text, tone in (
            (prompt.restored_text, "secondary"),
            (prompt.other_root_text, "warning"),
        ):
            if text:
                self.column.addWidget(widgets.label(text, tone=tone, wrap=True))

        card, layout = widgets.card(6)
        self.renames = widgets.Lines()
        self.renames.set_lines([(line, "") for line in prompt.rename_lines])
        layout.addWidget(self.renames)
        if prompt.more_text:
            layout.addWidget(widgets.label(prompt.more_text, "small"))
        self.column.addWidget(card)
        self.column.addWidget(widgets.label(prompt.question, wrap=True))

        buttons = self.add_buttons()
        self.revert_button = widgets.button(t("gui.recovery.revert"))
        self.keep_button = widgets.button(t("gui.recovery.keep"), "primary")
        self.keep_button.setDefault(True)
        buttons.addWidget(self.revert_button)
        buttons.addStretch(1)
        buttons.addWidget(self.keep_button)
        self.revert_button.clicked.connect(lambda: self._answer(True))
        self.keep_button.clicked.connect(lambda: self._answer(False))
        self.keep_button.setFocus()

    def _answer(self, revert: bool) -> None:
        if self.settle():
            self.answered.emit(revert)


class CloseDialog(_Dialog):
    """Closing the window while a batch runs asks first. This one does
    block its window, and only its window, until it is answered."""

    confirmed = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, t("gui.close.window"))
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.column.addWidget(widgets.label(t("gui.close.title"), "heading", wrap=True))
        self.column.addWidget(
            widgets.label(t("gui.close.text"), "secondary", wrap=True)
        )
        buttons = self.add_buttons()
        self.confirm_button = widgets.button(t("gui.close.confirm"))
        self.stay_button = widgets.button(t("gui.close.stay"), "primary")
        self.stay_button.setDefault(True)
        buttons.addWidget(self.confirm_button)
        buttons.addStretch(1)
        buttons.addWidget(self.stay_button)
        self.confirm_button.clicked.connect(self._confirm)
        self.stay_button.clicked.connect(self.reject)

    def _confirm(self) -> None:
        self.accept()
        self.confirmed.emit()
