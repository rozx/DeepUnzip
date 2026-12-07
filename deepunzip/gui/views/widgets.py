"""
Small building blocks of the views.
视图的小部件。

Widgets say what they are with Qt properties (`role`, `tone`, `mono`, ...);
`theme.style_sheet` gives each its look.
"""

import html
from typing import Optional, Sequence

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QLayout,
    QLayoutItem,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

# Lets a long path wrap after a separator instead of running out of view.
_BREAK = chr(0x200B)  # zero-width space


def breakable(text: str) -> str:
    """`text` for a wrapping label: it may break after a path separator."""
    return text.replace("/", "/" + _BREAK).replace("\\", "\\" + _BREAK)


def plain_tooltip(text: str) -> str:
    """A tooltip that shows `text` as it is. Qt guesses whether a tooltip is
    markup, and a file name may look like markup."""
    return f"<qt>{html.escape(text)}</qt>" if text else ""


def restyle(widget: QWidget, deep: bool = False, **properties: object) -> None:
    """Set style properties and apply the style sheet again when one changed.

    `deep` also restyles the children, for a rule like `#banner QLabel`.
    """
    changed = False
    for name, value in properties.items():
        if widget.property(name) != value:
            widget.setProperty(name, value)
            changed = True
    if not changed:
        return
    targets = [widget, *widget.findChildren(QWidget)] if deep else [widget]
    for target in targets:
        style = target.style()
        style.unpolish(target)
        style.polish(target)


def label(
    text: str = "",
    role: str = "",
    *,
    mono: bool = False,
    tone: str = "",
    wrap: bool = False,
) -> QLabel:
    """A text label. Texts are always plain: a file name is never markup."""
    widget = QLabel(breakable(text) if wrap else text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    if role:
        widget.setProperty("role", role)
    if mono:
        widget.setProperty("mono", True)
    if tone:
        widget.setProperty("tone", tone)
    return widget


def button(text: str, role: str = "", tip: str = "") -> QPushButton:
    widget = QPushButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    # Enter in a dialog presses its default button only.
    widget.setAutoDefault(False)
    if role:
        widget.setProperty("role", role)
    if tip:
        widget.setToolTip(tip)
    return widget


def progress(role: str = "") -> QProgressBar:
    """A bar from 0 to 100 without text."""
    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setTextVisible(False)
    if role:
        bar.setProperty("role", role)
    return bar


def frame(role: str = "plain", name: str = "") -> QFrame:
    widget = QFrame()
    widget.setProperty("role", role)
    if name:
        widget.setObjectName(name)
    return widget


def card(spacing: int = 8) -> tuple[QFrame, QVBoxLayout]:
    """A surface with a border, and its layout."""
    widget = frame("card")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(spacing)
    return widget, layout


def scroll(content: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(content)
    return area


def discard(widget: QWidget) -> None:
    """Take a widget that is no longer shown out of its parent, for good.

    Hidden first, and that order matters. A widget added to the layout of a
    parent that is on screen is not shown at once: Qt queues the show. Taken
    from its parent before that show ran, it would have none when it runs,
    and a widget without a parent is shown as a window of its own. That
    happens when a list is rebuilt twice before the event loop runs again
    (a burst of updates from the worker, as after a cancel): every line of
    the first build flashed up as a window. Qt leaves a widget alone that
    was hidden explicitly.
    """
    widget.hide()
    widget.setParent(None)
    widget.deleteLater()


def clear(layout: QLayout) -> None:
    """Remove everything from `layout`."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget() if item is not None else None
        if widget is not None:
            discard(widget)


class ElidedLabel(QLabel):
    """One line that is shortened in the middle when it does not fit, so
    both ends of a path stay readable. The tooltip has the whole text."""

    def __init__(self, text: str = "", role: str = "", tone: str = "") -> None:
        super().__init__()
        self._full = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        # Takes the width the layout has, whatever the text needs.
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(40)
        if role:
            self.setProperty("role", role)
        else:
            self.setProperty("mono", True)
        if tone:
            self.setProperty("tone", tone)
        self.set_full_text(text)

    def full_text(self) -> str:
        return self._full

    def set_full_text(self, text: str) -> None:
        if text == self._full and self.text():
            return
        self._full = text
        self.setToolTip(plain_tooltip(text))
        self._elide()

    def _elide(self) -> None:
        width = max(int(self.width()) - 2, 0)
        shown = self.fontMetrics().elidedText(
            self._full, Qt.TextElideMode.ElideMiddle, width
        )
        if shown != self.text():
            self.setText(shown)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._elide()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._elide()


class Lines(QFrame):
    """A column of one-line texts, each with a tone; changed only when the
    lines change, and then row by row.

    The rows are kept: a list that grows by one line (the archives of a run,
    its messages) gets one new label, and a row whose line is the same is
    not touched. Building every row again for each line added made a run
    with many lines slower with every line, and a burst of such updates
    stopped the window for minutes.
    """

    def __init__(self, mono: bool = True) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        self._mono = mono
        self._shown: Optional[tuple[tuple[str, str], ...]] = None
        self._rows: list[QLabel] = []
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)

    def set_lines(self, lines: Sequence[tuple[str, str]]) -> None:
        """`lines` are (text, tone) pairs."""
        wanted = tuple(lines)
        if wanted == self._shown:
            return
        shown = self._shown or ()
        self._shown = wanted
        for index, line in enumerate(wanted):
            if index >= len(self._rows):
                row = self._new_row(*line)
                self._rows.append(row)
                self._layout.addWidget(row)
            elif line != shown[index]:
                self._change_row(self._rows[index], *line)
        for row in self._rows[len(wanted) :]:
            self._layout.removeWidget(row)
            discard(row)
        del self._rows[len(wanted) :]

    def _new_row(self, text: str, tone: str) -> QLabel:
        if self._mono:
            return ElidedLabel(text, tone=tone)
        return label(text, tone=tone, wrap=True)

    def _change_row(self, row: QLabel, text: str, tone: str) -> None:
        if isinstance(row, ElidedLabel):
            row.set_full_text(text)
        else:
            row.setText(breakable(text))
        # A row made without a tone has no such property: "" is the same.
        if (row.property("tone") or "") != tone:
            restyle(row, tone=tone)

    def texts(self) -> list[str]:
        return [text for text, _tone in self._shown or ()]


def section(title: str) -> QLabel:
    """The small heading above a group."""
    return label(title, "section")


class FlowRow(QLayout):
    """A row of buttons that goes on in a next line when the width runs out,
    so a narrow window or a long translation never cuts a button off."""

    def __init__(self, spacing: int = 8) -> None:
        super().__init__()
        self._items: list[QLayoutItem] = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> Optional[QLayoutItem]:  # type: ignore[override]
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> Optional[QLayoutItem]:  # type: ignore[override]
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._place(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        # As narrow as its widest button: the rest goes on in more lines.
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(
            margins.left() + margins.right(), margins.top() + margins.bottom()
        )

    def _place(self, rect: QRect, move: bool) -> int:
        """Lay the items out in `rect` (only measure unless `move`); returns
        the height they take."""
        margins = self.contentsMargins()
        area = rect.adjusted(
            margins.left(), margins.top(), -margins.right(), -margins.bottom()
        )
        x, y, line_height = area.x(), area.y(), 0
        for item in self._items:
            if item.isEmpty():
                continue
            hint = item.sizeHint()
            if x > area.x() and x + hint.width() > area.right() + 1:
                x = area.x()
                y += line_height + self.spacing()
                line_height = 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self.spacing()
            line_height = max(line_height, hint.height())
        return int(y + line_height - rect.y() + margins.bottom())
