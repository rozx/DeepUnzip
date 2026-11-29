"""
The Rename rules page: the rules in the order they are tried, the selected
rule's fields, saving and restoring, and "Try a file".
“改名规则”页：按尝试顺序排列的规则、所选规则的字段、保存与恢复，以及“用文件试一试”。

The page renders `RuleEditor.view()` and calls the editor's methods for
what the user does; it decides nothing
(openspec/changes/archive/2026-11-29-add-gui-rule-editor).
`add_rules_page` builds it for a window.
"""

from typing import Callable, Optional, Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent, QShowEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from deepunzip.gui import rule_editor as model
from deepunzip.gui import theme
from deepunzip.gui.bridge import QtBackground
from deepunzip.gui.rule_editor import RuleEditor
from deepunzip.gui.views import widgets
from deepunzip.gui.views.dialogs import _Dialog
from deepunzip.gui.views.main_window import MainWindow
from deepunzip.gui.views.rail import ORDER_RULES
from deepunzip.gui.views.rule_form import RuleFormView, Switch, TrialPanel
from deepunzip.gui.views.services import Services, system_services
from deepunzip.modules.i18n import t

# What a question's buttons report.
ANSWER_RESTORE = "restore"
ANSWER_SAVE = "save"
ANSWER_DISCARD = "discard"


# Lets a long rule name wrap after an underscore.
_BREAK = chr(0x200B)  # zero-width space


class RuleName(QLabel):
    """The name of a rule, whole: it wraps where it does not fit."""

    def __init__(self) -> None:
        super().__init__()
        self._full = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setProperty("role", "path")

    def full_text(self) -> str:
        return self._full

    def set_full_text(self, text: str) -> None:
        if text != self._full:
            self._full = text
            self.setText(text.replace("_", "_" + _BREAK))


class RuleCard(QFrame):
    """One rule in the list: its switch, name, type and priority."""

    clicked = Signal(int)
    # (rule id, enabled)
    switched = Signal(int, bool)

    def __init__(self, rule_id: int) -> None:
        super().__init__()
        self.rule_id = rule_id
        self.setProperty("role", "card")
        self.setObjectName("ruleCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(10)
        self.switch = Switch(t("gui.rules.field.enabled"))
        self.switch.clicked.connect(
            lambda checked: self.switched.emit(self.rule_id, bool(checked))
        )
        row.addWidget(self.switch)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.name = RuleName()
        self.detail = widgets.label(role="small")
        texts.addWidget(self.name)
        texts.addWidget(self.detail)
        row.addLayout(texts, 1)

    def refresh(self, rule: model.RuleRow) -> None:
        self.name.set_full_text(rule.name)
        widgets.restyle(self.name, tone="" if rule.enabled else "secondary")
        self.detail.setText(rule.detail)
        widgets.restyle(self.detail, tone="warning" if rule.invalid else "")
        self.switch.setChecked(rule.enabled)
        widgets.restyle(self, selected=rule.selected, invalid=rule.invalid)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.rule_id)
        super().mousePressEvent(event)


class RuleList(QFrame):
    """The cards of the rules, in the order the editor gives them."""

    selected = Signal(int)
    switched = Signal(int, bool)

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        self._cards: dict[int, RuleCard] = {}
        self._order: list[int] = []
        content = QWidget()
        self._layout = QVBoxLayout(content)
        self._layout.setContentsMargins(12, 4, 12, 12)
        self._layout.setSpacing(8)
        self._layout.addStretch(1)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widgets.scroll(content))

    def cards(self) -> list[RuleCard]:
        return [self._cards[rule_id] for rule_id in self._order]

    def refresh(self, rules: Sequence[model.RuleRow]) -> None:
        order = [rule.id for rule in rules]
        if order != self._order:
            self._rebuild(order)
        for rule in rules:
            self._cards[rule.id].refresh(rule)

    def _rebuild(self, order: list[int]) -> None:
        for shown in self._cards.values():
            self._layout.removeWidget(shown)
        for rule_id in [known for known in self._cards if known not in order]:
            gone = self._cards.pop(rule_id)
            gone.setParent(None)
            gone.deleteLater()
        for position, rule_id in enumerate(order):
            if rule_id not in self._cards:
                card = RuleCard(rule_id)
                card.clicked.connect(self.selected)
                card.switched.connect(self.switched)
                self._cards[rule_id] = card
            # Before the stretch that keeps the cards at the top.
            self._layout.insertWidget(position, self._cards[rule_id])
        self._order = order


class QuestionDialog(_Dialog):
    """The page's question: restore the built-in rules, or what to do with
    unsaved edits before the page is left. It blocks its window, and only
    its window, until it is answered; closing it changes nothing."""

    # One of the ANSWER_ values.
    chosen = Signal(str)
    # Closed without an answer.
    dismissed = Signal()

    def __init__(self, question: model.Question, parent: QWidget) -> None:
        leaving = question.kind == model.QUESTION_LEAVE
        window = "gui.rules.leave.window" if leaving else "gui.rules.restore"
        super().__init__(parent, t(window))
        self.kind = question.kind
        self._settled = False
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.title = widgets.label(question.title, "heading", wrap=True)
        self.text = widgets.label(question.text, "secondary", wrap=True)
        self.column.addWidget(self.title)
        self.column.addWidget(self.text)

        buttons = self.add_buttons()
        if leaving:
            self.discard_button = widgets.button(t("gui.rules.leave.discard"))
            self.stay_button = widgets.button(t("gui.rules.leave.stay"))
            self.save_button = widgets.button(t("gui.rules.save"), "primary")
            self.save_button.setEnabled(question.can_save)
            default = self.save_button if question.can_save else self.stay_button
            default.setDefault(True)
            buttons.addWidget(self.discard_button)
            buttons.addStretch(1)
            buttons.addWidget(self.stay_button)
            buttons.addWidget(self.save_button)
            self.discard_button.clicked.connect(lambda: self._choose(ANSWER_DISCARD))
            self.save_button.clicked.connect(lambda: self._choose(ANSWER_SAVE))
        else:
            self.confirm_button = widgets.button(t("gui.rules.restore.confirm"))
            self.stay_button = widgets.button(t("gui.action.cancel"), "primary")
            self.stay_button.setDefault(True)
            buttons.addWidget(self.confirm_button)
            buttons.addStretch(1)
            buttons.addWidget(self.stay_button)
            self.confirm_button.clicked.connect(lambda: self._choose(ANSWER_RESTORE))
        self.stay_button.clicked.connect(self.reject)

    def _choose(self, answer: str) -> None:
        if not self._settled:
            self._settled = True
            self.chosen.emit(answer)

    def close_settled(self) -> None:
        """Close without reporting anything: the editor has its answer."""
        self._settled = True
        self.close()

    def reject(self) -> None:
        # Escape, the close button and "stay" end here.
        if not self._settled:
            self._settled = True
            self.dismissed.emit()
        super().reject()


def _notice(name: str) -> tuple[QFrame, QLabel, QHBoxLayout]:
    """A strip with a text and room for buttons."""
    strip = widgets.frame("", name)
    row = QHBoxLayout(strip)
    row.setContentsMargins(14, 8, 8, 8)
    row.setSpacing(8)
    text = widgets.label(wrap=True)
    row.addWidget(text, 1)
    return strip, text, row


class RulesPage(QFrame):
    """Renders the editor's view model and forwards the clicks and keys."""

    def __init__(self, editor: RuleEditor, services: Services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.editor = editor
        self._services = services
        self._dialog: Optional[QuestionDialog] = None
        # What the window does once the page may be left (see `before_leave`).
        self._proceed: Optional[Callable[[], None]] = None

        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self._build_top())
        column.addWidget(self._build_notices())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self._build_list())
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self.detail = QStackedWidget()
        self.form = RuleFormView()
        self.detail.addWidget(self.form)
        self.empty = widgets.label(t("gui.rules.empty"), "secondary", wrap=True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setContentsMargins(theme.MARGIN, 0, theme.MARGIN, 0)
        self.detail.addWidget(self.empty)
        right.addWidget(self.detail, 1)
        self.trial = TrialPanel()
        right.addWidget(self.trial)
        body.addLayout(right, 1)
        column.addLayout(body, 1)

        self.save_button.clicked.connect(lambda: editor.save())
        self.keep_button.clicked.connect(lambda: editor.save())
        for restore in (self.restore_button, self.file_restore, self.changed_restore):
            restore.clicked.connect(lambda: editor.request_restore())
        self.new_button.clicked.connect(lambda: editor.new_rule())
        self.list.selected.connect(editor.select)
        self.list.switched.connect(editor.set_enabled)
        self.form.edited.connect(editor.set_field)
        self.form.matching_chosen.connect(editor.set_matching_type)
        self.form.enabled_chosen.connect(editor.set_enabled)
        self.form.delete_clicked.connect(editor.delete)
        self.trial.choose_clicked.connect(self._choose_file)
        self.trial.again_clicked.connect(lambda: editor.try_again())

        editor.subscribe(self._render)
        self._render()

    # ---------- building ----------

    def _build_top(self) -> QFrame:
        top = widgets.frame("", "topBar")
        row = QHBoxLayout(top)
        row.setContentsMargins(theme.MARGIN, 14, theme.MARGIN, 14)
        row.setSpacing(theme.SPACING)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(widgets.label(t("gui.nav.rules"), "heading"))
        texts.addWidget(widgets.label(t("gui.rules.intro"), "secondary", wrap=True))
        self.source = widgets.label(wrap=True)
        texts.addWidget(self.source)
        self.applies = widgets.label(role="small", wrap=True)
        texts.addWidget(self.applies)
        row.addLayout(texts, 1)

        state = QVBoxLayout()
        state.setSpacing(4)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        self.restore_button = widgets.button(t("gui.rules.restore"))
        self.save_button = widgets.button(t("gui.rules.save"), "primary")
        buttons.addWidget(self.restore_button)
        buttons.addWidget(self.save_button)
        state.addLayout(buttons)
        right = Qt.AlignmentFlag.AlignRight
        self.unsaved = widgets.label(t("gui.rules.unsaved"), "small", tone="accent")
        state.addWidget(self.unsaved, 0, right)
        self.problem = widgets.label(role="small", tone="warning")
        state.addWidget(self.problem, 0, right)
        state.addStretch(1)
        row.addLayout(state)
        return top

    def _build_notices(self) -> QFrame:
        self.notices = widgets.frame()
        around = QVBoxLayout(self.notices)
        around.setContentsMargins(theme.MARGIN, theme.SPACING, theme.MARGIN, 0)
        around.setSpacing(8)
        # The user rules file is not valid and not used.
        self.file_notice, self.file_text, row = _notice("notice")
        self.file_restore = widgets.button(t("gui.rules.restore"))
        row.addWidget(self.file_restore)
        # The user file was saved with other built-in rules.
        self.changed_notice, self.changed_text, row = _notice("ruleNote")
        self.keep_button = widgets.button(t("gui.rules.keep"))
        self.changed_restore = widgets.button(t("gui.rules.restore"))
        row.addWidget(self.keep_button)
        row.addWidget(self.changed_restore)
        # The last save or restore failed.
        self.error_notice, self.error_text, _row = _notice("notice")
        for notice in (self.file_notice, self.changed_notice, self.error_notice):
            around.addWidget(notice)
        return self.notices

    def _build_list(self) -> QFrame:
        side = widgets.frame("", "queueColumn")
        side.setFixedWidth(theme.RULE_LIST_WIDTH)
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 16, 0, 0)
        column.setSpacing(6)
        title = widgets.section(t("gui.rules.list.title"))
        title.setContentsMargins(14, 0, 0, 0)
        column.addWidget(title)
        self.list = RuleList()
        column.addWidget(self.list, 1)
        below = QHBoxLayout()
        below.setContentsMargins(12, 6, 12, 12)
        self.new_button = widgets.button(t("gui.rules.new"))
        below.addWidget(self.new_button, 1)
        column.addLayout(below)
        return side

    # ---------- what the user does ----------

    def _choose_file(self) -> None:
        title = t("gui.rules.try.choose_title")
        files = self._services.choose_files(self, title)
        if files:
            self.editor.try_file(files[0])

    def before_leave(self, proceed: Callable[[], None]) -> bool:
        """The window asks before it shows another page. True: go on.
        False: the page asks about its unsaved edits first, and calls
        `proceed` when it may be left after all."""
        if self.editor.request_leave():
            return True
        self._proceed = proceed
        return False

    def dialog(self) -> Optional[QuestionDialog]:
        """The dialog of the open question, if there is one."""
        return self._dialog

    def _answer(self, answer: str) -> None:
        proceed, self._proceed = self._proceed, None
        if answer == ANSWER_RESTORE:
            self.editor.confirm_restore()
            return
        if answer == ANSWER_SAVE:
            left = self.editor.leave_save()
        else:
            left = self.editor.leave_discard()
        if left and proceed is not None:
            proceed()

    def _dismissed(self) -> None:
        self._proceed = None
        self.editor.close_question()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.editor.shown()

    # ---------- rendering ----------

    def _render(self) -> None:
        view = self.editor.view()
        self.source.setText(widgets.breakable(view.source_text))
        self.applies.setText(view.applies_text)
        self.unsaved.setVisible(view.dirty)
        self.problem.setText(view.problem_text)
        self.problem.setVisible(bool(view.problem_text))
        self.save_button.setEnabled(view.can_save)
        self.keep_button.setEnabled(view.can_save)
        self.restore_button.setEnabled(view.can_restore)
        for notice, label, text in (
            (self.file_notice, self.file_text, view.file_problem),
            (self.changed_notice, self.changed_text, view.builtin_changed_text),
            (self.error_notice, self.error_text, view.error),
        ):
            label.setText(widgets.breakable(text))
            notice.setVisible(bool(text))
        shown = (view.file_problem, view.builtin_changed_text, view.error)
        self.notices.setVisible(any(shown))
        self.list.refresh(view.rows)
        if view.form is None:
            self.detail.setCurrentWidget(self.empty)
        else:
            self.form.refresh(view.form, view.can_delete)
            self.detail.setCurrentWidget(self.form)
        self.trial.refresh(view.trial)
        self._sync_question(view.question)

    def _sync_question(self, question: Optional[model.Question]) -> None:
        """Show the dialog of the editor's question and no other."""
        shown = self._dialog
        if shown is not None and (question is None or shown.kind != question.kind):
            self._dialog = None
            shown.close_settled()
            shown.deleteLater()
        if question is None or self._dialog is not None:
            return
        dialog = QuestionDialog(question, self.window())
        dialog.chosen.connect(self._answer)
        dialog.dismissed.connect(self._dismissed)
        self._dialog = dialog
        dialog.open()


def add_rules_page(
    window: MainWindow,
    services: Optional[Services] = None,
    editor: Optional[RuleEditor] = None,
) -> RulesPage:
    """Add the page to `window`, at its place in the rail.

    Without an `editor`, the page gets one that tries a file off the
    interface thread. `services` are the ones the window was given (the
    system's when none are).
    """
    if editor is None:
        editor = RuleEditor(background=QtBackground())
    page = RulesPage(editor, services or system_services())
    window.add_page(t("gui.nav.rules"), page, ORDER_RULES, "rules")
    return page
