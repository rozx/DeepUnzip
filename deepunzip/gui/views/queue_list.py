"""
The queue column: one card per entry.
队列栏：每个条目一张卡片。
"""

import os
from typing import Optional, Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from deepunzip.gui import theme
from deepunzip.gui.view_model import EntryState, QueueEntry
from deepunzip.gui.views import widgets
from deepunzip.modules.i18n import t

# How an entry's state is coloured (see `theme.style_sheet`, `tone`).
STATE_TONES = {
    EntryState.WAITING: "secondary",
    EntryState.RUNNING: "second",
    EntryState.NEEDS_ANSWER: "accent",
    EntryState.DONE: "success",
    EntryState.DONE_UNRESOLVED: "warning",
    EntryState.CANCELLED: "secondary",
    EntryState.FAILED: "warning",
}

# A card lists this many of an entry's files; the detail pane lists all.
FILES_SHOWN = 4


def listed_paths(entry: QueueEntry) -> list[str]:
    """The paths added for an entry, as shown under its root: relative to
    it, and without the root itself (a folder entry lists nothing)."""
    names = []
    for path in entry.paths:
        relative = os.path.relpath(path, entry.root)
        if relative != os.curdir:
            names.append(relative)
    return names


class EntryCard(QFrame):
    """One entry: root, listed files, state, and a thin bar while it runs."""

    clicked = Signal(int)
    remove_clicked = Signal(int)

    def __init__(self, entry_id: int) -> None:
        super().__init__()
        self.entry_id = entry_id
        self.setProperty("role", "card")
        self.setObjectName("entryCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        # The remove button is a full-size control in the card's corner.
        layout.setContentsMargins(12, 2, 2, 12)
        layout.setSpacing(0)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.root = widgets.ElidedLabel(role="path")
        # As high as the button, so the row is the same without it.
        self.root.setMinimumHeight(theme.CONTROL_HEIGHT)
        top.addWidget(self.root, 1)
        self.remove = widgets.button("×", "remove", t("gui.entry.remove"))
        self.remove.clicked.connect(lambda: self.remove_clicked.emit(self.entry_id))
        top.addWidget(self.remove)
        layout.addLayout(top)

        below = QVBoxLayout()
        below.setContentsMargins(0, 0, 10, 0)
        below.setSpacing(6)
        self.files = widgets.Lines()
        below.addWidget(self.files)
        self.state = widgets.label(role="small")
        below.addWidget(self.state)
        self.bar = widgets.progress("thin")
        below.addWidget(self.bar)
        layout.addLayout(below)

    def refresh(self, entry: QueueEntry, selected: bool) -> None:
        self.root.set_full_text(entry.root)
        names = listed_paths(entry)
        lines = [(name, "secondary") for name in names[:FILES_SHOWN]]
        if len(names) > FILES_SHOWN:
            more = t("line.more", count=len(names) - FILES_SHOWN)
            lines.append((more, "secondary"))
        self.files.set_lines(lines)
        self.files.setVisible(bool(lines))
        self.state.setText(entry.state_text)
        widgets.restyle(self.state, tone=STATE_TONES[entry.state])
        self.remove.setVisible(entry.is_waiting)
        self.bar.setVisible(entry.live is not None)
        if entry.live is not None:
            self.bar.setValue(entry.live.overall_percent)
        widgets.restyle(self, selected=selected)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.entry_id)
        super().mousePressEvent(event)


class QueueList(QFrame):
    """The cards of the queue, in its order."""

    selected = Signal(int)
    remove_requested = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        self._cards: dict[int, EntryCard] = {}
        self._order: list[int] = []
        content = QWidget()
        self._layout = QVBoxLayout(content)
        self._layout.setContentsMargins(12, 4, 12, 12)
        self._layout.setSpacing(10)
        self._layout.addStretch(1)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widgets.scroll(content))

    def card(self, entry_id: int) -> Optional[EntryCard]:
        return self._cards.get(entry_id)

    def cards(self) -> list[EntryCard]:
        return [self._cards[entry_id] for entry_id in self._order]

    def refresh(
        self, entries: Sequence[QueueEntry], selected_id: Optional[int]
    ) -> None:
        order = [entry.id for entry in entries]
        if order != self._order:
            self._rebuild(order)
        for entry in entries:
            self._cards[entry.id].refresh(entry, entry.id == selected_id)

    def _rebuild(self, order: list[int]) -> None:
        for shown in self._cards.values():
            self._layout.removeWidget(shown)
        for entry_id in [known for known in self._cards if known not in order]:
            gone = self._cards.pop(entry_id)
            gone.setParent(None)
            gone.deleteLater()
        for position, entry_id in enumerate(order):
            if entry_id not in self._cards:
                card = EntryCard(entry_id)
                card.clicked.connect(self.selected)
                card.remove_clicked.connect(self.remove_requested)
                self._cards[entry_id] = card
            # Before the stretch that keeps the cards at the top.
            self._layout.insertWidget(position, self._cards[entry_id])
        self._order = order
