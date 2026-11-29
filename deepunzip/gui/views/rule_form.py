"""
The right side of the Rename rules page: the selected rule's fields, and
"Try a file".
“改名规则”页的右侧：所选规则的各个字段，以及“用文件试一试”。

Both render what `rule_editor` gives them (`RuleForm`, `TrialView`) and
report what was typed or pressed, with the id of the rule it was for.
"""

from typing import Optional

from PySide6.QtCore import QSize, Qt, Signal, SignalInstance
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from deepunzip.gui import rule_editor as model
from deepunzip.gui import theme
from deepunzip.gui.views import widgets
from deepunzip.modules.i18n import t

# How the answer of a trial is coloured (see `theme.style_sheet`, `tone`).
OUTCOME_TONES = {
    model.OUTCOME_RULE: "success",
    model.OUTCOME_REPAIR: "success",
    model.OUTCOME_UNCHANGED: "",
    model.OUTCOME_INVALID: "warning",
    model.OUTCOME_FAILED: "warning",
}


class Switch(QAbstractButton):
    """An on/off switch: a track with a knob."""

    def __init__(self, tip: str = "") -> None:
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(*theme.SWITCH_SIZE)
        if tip:
            self.setToolTip(tip)

    def sizeHint(self) -> QSize:
        return QSize(*theme.SWITCH_SIZE)

    def paintEvent(self, event: QPaintEvent) -> None:
        width, height = int(self.width()), int(self.height())
        on = bool(self.isChecked())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.ACCENT if on else theme.CONTROL_BORDER))
        painter.drawRoundedRect(0, 0, width, height, height / 2, height / 2)
        knob = height - 2 * theme.SWITCH_GAP
        left = width - theme.SWITCH_GAP - knob if on else theme.SWITCH_GAP
        painter.setBrush(QColor(theme.ON_ACCENT if on else theme.TEXT))
        painter.drawEllipse(left, theme.SWITCH_GAP, knob, knob)
        painter.end()


class FieldBox(QFrame):
    """One text field of a rule: what it is, its JSON key, the text, what
    the text is matched against, and what is wrong with it."""

    # The text as it is after a key press.
    edited = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.label = widgets.label()
        # The key gives way when the two do not fit side by side.
        self.key = widgets.ElidedLabel(tone="secondary")
        top.addWidget(self.label)
        top.addWidget(self.key, 1)
        column.addLayout(top)
        self.edit = QLineEdit()
        # Only what the user types, never what `refresh` writes.
        self.edit.textEdited.connect(self.edited)
        column.addWidget(self.edit)
        # Right under the text it is about.
        self.problems = widgets.label(tone="warning", wrap=True)
        column.addWidget(self.problems)
        self.help = widgets.label(role="small", wrap=True)
        column.addWidget(self.help)

    def refresh(self, field: model.FieldView) -> None:
        self.label.setText(field.label)
        self.key.set_full_text(field.key)
        # Not while it is the same: writing it would move the cursor.
        if str(self.edit.text()) != field.value:
            self.edit.setText(field.value)
        self.edit.setEnabled(field.enabled)
        self.help.setText(field.help)
        self.help.setVisible(bool(field.help))
        self.problems.setText(widgets.breakable("\n".join(field.problems)))
        self.problems.setVisible(bool(field.problems))
        widgets.restyle(self.edit, invalid=bool(field.problems))


class RuleFormView(QFrame):
    """The fields of the selected rule."""

    # (rule id, JSON key, text)
    edited = Signal(int, str, str)
    # (rule id, matching type)
    matching_chosen = Signal(int, str)
    # (rule id, enabled)
    enabled_chosen = Signal(int, bool)
    delete_clicked = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        self._rule_id: Optional[int] = None
        content = QWidget()
        outer = QVBoxLayout(content)
        outer.setContentsMargins(theme.MARGIN, 20, theme.MARGIN, theme.MARGIN)
        outer.setSpacing(theme.SPACING)
        around = QVBoxLayout(self)
        around.setContentsMargins(0, 0, 0, 0)
        self.area = widgets.scroll(content)
        around.addWidget(self.area)

        card, column = widgets.card(theme.SPACING)
        card.setObjectName("ruleForm")
        outer.addWidget(card)
        outer.addStretch(1)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.switch = Switch()
        self.switch.clicked.connect(
            lambda checked: self._report(self.enabled_chosen, bool(checked))
        )
        top.addWidget(self.switch)
        top.addWidget(widgets.label(t("gui.rules.field.enabled")))
        top.addStretch(1)
        self.delete_button = widgets.button(t("gui.rules.delete"))
        self.delete_button.clicked.connect(lambda: self._report(self.delete_clicked))
        top.addWidget(self.delete_button)
        column.addLayout(top)

        self.name = self._field("name")
        column.addWidget(self.name)
        pair = QHBoxLayout()
        pair.setSpacing(theme.SPACING_LARGE)
        self.priority = self._field("priority")
        self.type = self._field("type")
        pair.addWidget(self.priority, 1)
        pair.addWidget(self.type, 1)
        column.addLayout(pair)

        heading = QHBoxLayout()
        heading.setSpacing(8)
        self.matching_label = widgets.label()
        self.matching_key = widgets.ElidedLabel(tone="secondary")
        heading.addWidget(self.matching_label)
        heading.addWidget(self.matching_key, 1)
        choices = QVBoxLayout()
        choices.setSpacing(0)
        choices.addLayout(heading)
        self._group = QButtonGroup(self)
        self.matching: dict[str, QRadioButton] = {}
        for value in model.MATCHING_TYPES:
            radio = QRadioButton()
            radio.setCursor(Qt.CursorShape.PointingHandCursor)
            radio.clicked.connect(
                lambda _checked=False, value=value: self._report(
                    self.matching_chosen, value
                )
            )
            self._group.addButton(radio)
            self.matching[value] = radio
            choices.addWidget(radio)
        self.matching_problems = widgets.label(tone="warning", wrap=True)
        choices.addWidget(self.matching_problems)
        column.addLayout(choices)

        self.filename_pattern = self._field("filename_pattern")
        column.addWidget(self.filename_pattern)
        self.ext_pattern = self._field("ext_pattern")
        column.addWidget(self.ext_pattern)
        self.hint = widgets.label(tone="accent", wrap=True)
        column.addWidget(self.hint)
        self.problems = widgets.label(tone="warning", wrap=True)
        column.addWidget(self.problems)

    def _field(self, key: str) -> FieldBox:
        box = FieldBox()
        box.edited.connect(lambda text: self._report(self.edited, key, str(text)))
        return box

    def _report(self, signal: SignalInstance, *values: object) -> None:
        """Report something that was done to the rule that is shown."""
        if self._rule_id is not None:
            signal.emit(self._rule_id, *values)

    def refresh(self, form: model.RuleForm, can_delete: bool) -> None:
        self._rule_id = form.id
        self.switch.setChecked(form.enabled)
        self.delete_button.setEnabled(can_delete)
        self.name.refresh(form.name)
        self.priority.refresh(form.priority)
        self.type.refresh(form.type)
        self.matching_label.setText(form.matching_type.label)
        self.matching_key.set_full_text(form.matching_type.key)
        for choice in form.matching_choices:
            radio = self.matching[choice.value]
            radio.setText(choice.label)
            radio.setChecked(choice.selected)
        problems = "\n".join(form.matching_type.problems)
        self.matching_problems.setText(widgets.breakable(problems))
        self.matching_problems.setVisible(bool(problems))
        self.filename_pattern.refresh(form.filename_pattern)
        self.ext_pattern.refresh(form.ext_pattern)
        self.hint.setText(form.hint)
        self.hint.setVisible(bool(form.hint))
        self.problems.setText(widgets.breakable("\n".join(form.problems)))
        self.problems.setVisible(bool(form.problems))


class TrialPanel(QFrame):
    """Choose a real file ("Try a file") and see what the rules would do."""

    choose_clicked = Signal()
    again_clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("trialPanel")
        column = QVBoxLayout(self)
        column.setContentsMargins(theme.MARGIN, 14, theme.MARGIN, 16)
        column.setSpacing(8)
        column.addWidget(widgets.section(t("gui.rules.try.title")))
        self.explanation = widgets.label(role="small", wrap=True)
        column.addWidget(self.explanation)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.choose_button = widgets.button(t("gui.rules.try.choose"))
        self.choose_button.clicked.connect(self.choose_clicked)
        self.again_button = widgets.button(t("gui.rules.try.again"))
        self.again_button.clicked.connect(self.again_clicked)
        self.path = widgets.ElidedLabel(role="path", tone="secondary")
        row.addWidget(self.choose_button)
        row.addWidget(self.again_button)
        row.addWidget(self.path, 1)
        column.addLayout(row)

        self.headline = widgets.label(wrap=True)
        column.addWidget(self.headline)
        self.detail = widgets.label(role="secondary", wrap=True)
        column.addWidget(self.detail)
        self.problems = widgets.Lines(mono=False)
        column.addWidget(self.problems)

    def refresh(self, trial: model.TrialView) -> None:
        self.explanation.setText(trial.explanation)
        self.path.set_full_text(trial.path)
        self.again_button.setEnabled(trial.can_retry)
        self.headline.setText(widgets.breakable(trial.headline))
        self.headline.setVisible(bool(trial.headline))
        tone = "second" if trial.running else OUTCOME_TONES.get(trial.outcome, "")
        widgets.restyle(self.headline, tone=tone)
        self.detail.setText(widgets.breakable(trial.detail))
        self.detail.setVisible(bool(trial.detail))
        self.problems.set_lines([(text, "warning") for text in trial.problems])
        self.problems.setVisible(bool(trial.problems))
