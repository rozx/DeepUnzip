"""
The detail pane: the selected entry while it waits, runs, or has finished,
and next to it, on a tab of its own, the folder passwords of its root.
详情面板：所选条目在等待、运行或完成时的内容；另一个标签页是其文件夹的密码。
"""

from typing import Iterator, Optional, Sequence

from PySide6.QtCore import QSize, Qt, Signal, SignalInstance
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from deepunzip.gui import theme
from deepunzip.gui import view_model as vm
from deepunzip.gui.overview import OverviewView
from deepunzip.gui.views import widgets
from deepunzip.gui.views.password_views import FolderPasswordsTab
from deepunzip.gui.views.queue_list import STATE_TONES, listed_paths
from deepunzip.modules.i18n import t

# How deep a level of the lineage is indented, in pixels.
INDENT = 18


def _message_lines(messages: Sequence[vm.Message]) -> list[tuple[str, str]]:
    return [
        (message.text, "warning" if message.level == "warning" else "secondary")
        for message in messages
    ]


def _lineage_lines(
    nodes: Sequence[vm.LineageNode], depth: int = 0
) -> Iterator[tuple[int, str, str]]:
    """The lineage as (depth, text, tone), in reading order."""
    for node in nodes:
        yield depth, node.text, ""
        if node.note:
            yield depth + 1, node.note, "secondary"
        for volume in node.volumes:
            yield depth + 1, volume.text, "secondary"
            if volume.note:
                yield depth + 2, volume.note, "secondary"
        yield from _lineage_lines(node.children, depth + 1)


class _EntryView(QFrame):
    """What the three views share: a scrolling column that starts with the
    entry's root and state."""

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        content = QWidget()
        self.column = QVBoxLayout(content)
        self.column.setContentsMargins(theme.MARGIN, 20, theme.MARGIN, theme.MARGIN)
        self.column.setSpacing(theme.SPACING)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widgets.scroll(content))

        self.root = widgets.ElidedLabel(role="path")
        self.state = widgets.label()
        self.column.addWidget(self.root)
        self.column.addWidget(self.state)

    def render_header(self, entry: vm.QueueEntry, extra: str = "") -> None:
        self.root.set_full_text(entry.root)
        text = entry.state_text if not extra else f"{entry.state_text} · {extra}"
        self.state.setText(text)
        widgets.restyle(self.state, tone=STATE_TONES[entry.state])

    def add_messages(self) -> None:
        self.messages_title = widgets.section(t("gui.section.messages"))
        self.messages_card, layout = widgets.card()
        self.messages = widgets.Lines(mono=False)
        layout.addWidget(self.messages)
        self.column.addWidget(self.messages_title)
        self.column.addWidget(self.messages_card)

    def render_messages(self, entry: vm.QueueEntry) -> None:
        self.messages.set_lines(_message_lines(entry.messages))
        self.messages_title.setVisible(bool(entry.messages))
        self.messages_card.setVisible(bool(entry.messages))


class WaitingView(_EntryView):
    """Before Start: what is in the folder, what will happen when it runs,
    the output folder, and removing the entry."""

    change_output = Signal()
    reset_output = Signal()
    remove = Signal()

    def __init__(self) -> None:
        super().__init__()
        # ---------- in this folder (read in the background) ----------
        contents_card, contents = widgets.card()
        contents.addWidget(widgets.section(t("gui.overview.contents")))
        self.looking = widgets.label(t("gui.overview.looking"), "secondary")
        self.summary = widgets.label(wrap=True)
        self.disguised = widgets.label(tone="warning", wrap=True)
        self.others = widgets.label(role="secondary", wrap=True)
        self.overview_error = widgets.label(tone="warning", wrap=True)
        for label in (
            self.looking,
            self.summary,
            self.disguised,
            self.others,
            self.overview_error,
        ):
            contents.addWidget(label)
        self.rows = QWidget()
        self._rows = QGridLayout(self.rows)
        self._rows.setContentsMargins(0, 4, 0, 0)
        self._rows.setHorizontalSpacing(theme.SPACING)
        self._rows.setVerticalSpacing(4)
        self._rows.setColumnStretch(0, 1)
        contents.addWidget(self.rows)
        self.more = widgets.label(role="small", wrap=True)
        contents.addWidget(self.more)
        self.column.addWidget(contents_card)

        # ---------- when it runs ----------
        plan_card, plan = widgets.card()
        plan.addWidget(widgets.section(t("gui.overview.plan")))
        self.passwords = widgets.label(wrap=True)
        self.originals = widgets.label(wrap=True)
        plan.addWidget(self.passwords)
        plan.addWidget(self.originals)
        self.column.addWidget(plan_card)

        output_card, output = widgets.card()
        output.addWidget(widgets.section(t("gui.entry.output")))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.output = widgets.ElidedLabel(role="path")
        row.addWidget(self.output, 1)
        self.reset = widgets.button(t("gui.entry.default_output"))
        self.reset.clicked.connect(self.reset_output)
        row.addWidget(self.reset)
        self.change = widgets.button(t("gui.entry.change"))
        self.change.clicked.connect(self.change_output)
        row.addWidget(self.change)
        output.addLayout(row)
        # Why the folder that was chosen last cannot be used.
        self.refusal = widgets.label(tone="warning", wrap=True)
        output.addWidget(self.refusal)
        self.column.addWidget(output_card)

        self.added_card, added = widgets.card()
        added.addWidget(widgets.section(t("gui.entry.added")))
        self.added = widgets.Lines()
        added.addWidget(self.added)
        self.column.addWidget(self.added_card)

        self.column.addWidget(
            widgets.label(t("gui.entry.waiting_hint"), "hint", wrap=True)
        )
        actions = QHBoxLayout()
        self.remove_button = widgets.button(t("gui.entry.remove"))
        self.remove_button.clicked.connect(self.remove)
        actions.addWidget(self.remove_button)
        actions.addStretch(1)
        self.column.addLayout(actions)
        self.column.addStretch(1)

    def row_names(self) -> list[str]:
        """The names listed under "In this folder", top to bottom."""
        names = []
        for index in range(self._rows.rowCount()):
            item = self._rows.itemAtPosition(index, 0)
            widget = item.widget() if item is not None else None
            if isinstance(widget, widgets.ElidedLabel):
                names.append(widget.full_text())
        return names

    def render_overview(self, view: Optional[OverviewView]) -> None:
        looking = view is None or view.looking
        self.looking.setVisible(looking)
        for label, text in (
            (self.summary, "" if view is None else view.summary),
            (self.disguised, "" if view is None else view.disguised),
            (self.others, "" if view is None else view.others),
            (self.overview_error, "" if view is None else view.error),
            (self.more, "" if view is None else view.more),
            (self.passwords, "" if view is None else view.passwords),
            (self.originals, "" if view is None else view.originals),
        ):
            label.setText(widgets.breakable(text))
            label.setVisible(bool(text))
        while self._rows.count():
            item = self._rows.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        rows = () if view is None else view.contents
        for index, row in enumerate(rows):
            name = widgets.ElidedLabel(role="path")
            name.set_full_text(row.name)
            note = widgets.label(
                row.note, "small", tone="warning" if row.disguised else ""
            )
            size = widgets.label(row.size, "secondary")
            size.setAlignment(Qt.AlignmentFlag.AlignRight)
            self._rows.addWidget(name, index, 0)
            self._rows.addWidget(note, index, 1)
            self._rows.addWidget(size, index, 2)
        self.rows.setVisible(bool(rows))

    def refresh(
        self,
        entry: vm.QueueEntry,
        refusal: str,
        overview: Optional[OverviewView] = None,
    ) -> None:
        self.render_header(entry)
        self.render_overview(overview)
        self.output.set_full_text(entry.output_dir)
        self.reset.setVisible(entry.chosen_output is not None)
        self.refusal.setText(widgets.breakable(refusal))
        self.refusal.setVisible(bool(refusal))
        names = listed_paths(entry)
        self.added.set_lines([(name, "") for name in names])
        self.added_card.setVisible(bool(names))


class RunningView(_EntryView):
    """While the entry runs: counts, the two bars, the lines, the messages."""

    def __init__(self) -> None:
        super().__init__()
        overall_card, overall = widgets.card()
        row = QHBoxLayout()
        row.setSpacing(theme.SPACING)
        row.addWidget(widgets.section(t("live.overall")))
        row.addStretch(1)
        self.done = widgets.label(role="small", tone="success")
        self.pending = widgets.label(role="small")
        self.archives = widgets.label()
        for counter in (self.done, self.pending, self.archives):
            row.addWidget(counter)
        overall.addLayout(row)
        self.overall_bar = widgets.progress()
        overall.addWidget(self.overall_bar)
        self.column.addWidget(overall_card)

        current_card, current = widgets.card()
        row = QHBoxLayout()
        row.setSpacing(theme.SPACING)
        row.addWidget(widgets.section(t("live.current")))
        row.addStretch(1)
        self.bytes = widgets.label(role="small", mono=True)
        self.percent = widgets.label(tone="second")
        row.addWidget(self.bytes)
        row.addWidget(self.percent)
        current.addLayout(row)
        self.current = widgets.ElidedLabel(role="path")
        current.addWidget(self.current)
        self.current_bar = widgets.progress("current")
        current.addWidget(self.current_bar)
        self.column.addWidget(current_card)

        self.column.addWidget(widgets.section(t("gui.section.archives")))
        lines_card, lines = widgets.card()
        self.lines = widgets.Lines()
        lines.addWidget(self.lines)
        self.column.addWidget(lines_card)
        self.add_messages()
        self.column.addStretch(1)

    def refresh(self, entry: vm.QueueEntry) -> None:
        live = entry.live or vm.LiveView()
        self.render_header(entry, live.round_text)
        self.done.setText(t("gui.running.done", count=live.done))
        self.pending.setText(t("gui.running.pending", count=live.pending))
        self.archives.setText(live.archives_text)
        self.overall_bar.setValue(live.overall_percent)

        item = live.current
        self.current.set_full_text(item.name if item else t("gui.running.no_current"))
        widgets.restyle(self.current, tone="" if item else "secondary")
        self.percent.setText(f"{item.percent}%" if item else "")
        self.bytes.setText(item.bytes_text if item else "")
        self.current_bar.setValue(item.percent if item else 0)

        lines = [
            (line.text, "warning" if line.unresolved else "") for line in live.lines
        ]
        self.lines.set_lines(lines or [(t("gui.running.no_lines"), "secondary")])
        self.render_messages(entry)


class FinishedView(_EntryView):
    """After the run: what it ended with, and what to do about the rest."""

    open_output = Signal()
    requeue = Signal()
    remove = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._shown: Optional[vm.ResultView] = None
        self.state.hide()  # the banner says it
        self.banner = widgets.frame("", "banner")
        banner = QVBoxLayout(self.banner)
        banner.setContentsMargins(16, 12, 16, 12)
        self.headline = widgets.label(wrap=True)
        banner.addWidget(self.headline)
        self.column.addWidget(self.banner)

        # Goes on in a second line when the pane is narrow.
        actions = widgets.FlowRow(8)
        self.open_button = widgets.button(t("gui.result.open_output"), "primary")
        self.open_button.clicked.connect(self.open_output)
        actions.addWidget(self.open_button)
        self.requeue_button = widgets.button(t("gui.result.requeue"))
        self.requeue_button.clicked.connect(self.requeue)
        actions.addWidget(self.requeue_button)
        # Takes the entry out of the queue; no file is touched.
        self.remove_button = widgets.button(t("gui.entry.remove"))
        self.remove_button.clicked.connect(self.remove)
        actions.addWidget(self.remove_button)
        self.column.addLayout(actions)
        # Why the output folder could not be opened.
        self.note = widgets.label(tone="warning", wrap=True)
        self.column.addWidget(self.note)

        # Filled per result: the unresolved items, the lineage, the summary.
        self.body = QVBoxLayout()
        self.body.setSpacing(theme.SPACING)
        self.column.addLayout(self.body)
        self.add_messages()
        self.column.addStretch(1)

    def refresh(self, entry: vm.QueueEntry, open_failed: str) -> None:
        result = entry.result or vm.ResultView(vm.FAILED, entry.failure)
        self.render_header(entry)
        self.headline.setText(widgets.breakable(result.headline))
        widgets.restyle(self.banner, deep=True, status=result.status)
        self.open_button.setEnabled(bool(result.output_dir))
        self.note.setText(widgets.breakable(open_failed))
        self.note.setVisible(bool(open_failed))
        if result != self._shown:
            self._shown = result
            self._fill(result)
        self.render_messages(entry)

    def _fill(self, result: vm.ResultView) -> None:
        widgets.clear(self.body)
        if result.unresolved:
            self.body.addWidget(widgets.section(t("gui.section.unresolved")))
            for row in result.unresolved:
                self.body.addWidget(_unresolved_card(row))
        if result.lineage:
            self.body.addWidget(widgets.section(t("gui.section.lineage")))
            card, layout = widgets.card(6)
            for depth, text, tone in _lineage_lines(result.lineage):
                line = widgets.ElidedLabel(text, tone=tone)
                line.setContentsMargins(depth * INDENT, 0, 0, 0)
                layout.addWidget(line)
            self.body.addWidget(card)
        if result.summary:
            self.body.addWidget(widgets.section(t("gui.section.summary")))
            card, layout = widgets.card(6)
            for text in result.summary:
                layout.addWidget(widgets.label(text, wrap=True))
            self.body.addWidget(card)


def _unresolved_card(row: vm.UnresolvedRow) -> QFrame:
    """One item that was not extracted: its name on disk, why, and where
    it is now."""
    card, layout = widgets.card(4)
    card.setObjectName("unresolved")
    top = QHBoxLayout()
    top.setSpacing(theme.SPACING)
    top.addWidget(widgets.ElidedLabel(row.name, role="path"), 1)
    top.addWidget(widgets.label(row.reason_text, tone="warning"))
    layout.addLayout(top)
    layout.addWidget(widgets.label(row.location, "secondary", wrap=True))
    return card


class DetailPane(QStackedWidget):
    """Shows the view that fits the selected entry's state."""

    change_output = Signal(int)
    reset_output = Signal(int)
    remove = Signal(int)
    open_output = Signal(int)
    requeue = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._entry_id: Optional[int] = None
        self.nothing = widgets.frame()
        self.waiting = WaitingView()
        self.running = RunningView()
        self.finished = FinishedView()
        for view in (self.nothing, self.waiting, self.running, self.finished):
            self.addWidget(view)
        for signal, forward in (
            (self.waiting.change_output, self.change_output),
            (self.waiting.reset_output, self.reset_output),
            (self.waiting.remove, self.remove),
            (self.finished.open_output, self.open_output),
            (self.finished.requeue, self.requeue),
            (self.finished.remove, self.remove),
        ):
            signal.connect(lambda forward=forward: self._forward(forward))

    def _forward(self, signal: SignalInstance) -> None:
        if self._entry_id is not None:
            signal.emit(self._entry_id)

    def refresh(
        self,
        entry: Optional[vm.QueueEntry],
        refusal: str = "",
        open_failed: str = "",
        overview: Optional[OverviewView] = None,
    ) -> None:
        """Show `entry`. `refusal` says why the output folder that was
        chosen last cannot be used; `open_failed` that the output folder
        could not be opened; `overview` is what a waiting entry shows of its
        folder and its run."""
        self._entry_id = entry.id if entry is not None else None
        if entry is None:
            self.setCurrentWidget(self.nothing)
        elif entry.is_waiting:
            self.waiting.refresh(entry, refusal, overview)
            self.setCurrentWidget(self.waiting)
        elif entry.is_finished:
            self.finished.refresh(entry, open_failed)
            self.setCurrentWidget(self.finished)
        else:
            self.running.refresh(entry)
            self.setCurrentWidget(self.running)


class TabButton(QPushButton):
    """A tab of the detail pane: its title, and a count when it has one."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.setProperty("role", "tab")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(title)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 14, 0)
        row.setSpacing(8)
        self.title = widgets.label(title, "tabTitle")
        self.badge = widgets.label(role="badge")
        for part in (self.title, self.badge):
            # A click on the text is a click on the tab.
            part.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row.addWidget(part, 0, Qt.AlignmentFlag.AlignVCenter)
        self.badge.hide()
        self.toggled.connect(
            lambda checked: widgets.restyle(self.title, selected=bool(checked))
        )

    def set_badge(self, text: str) -> None:
        self.badge.setText(text)
        self.badge.setVisible(bool(text))
        self.updateGeometry()

    def sizeHint(self) -> QSize:
        # The button has no text of its own: it is as wide as its parts.
        layout = self.layout()
        assert layout is not None
        return layout.sizeHint().expandedTo(QSize(0, theme.TAB_HEIGHT))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()


class EntryTabs(QFrame):
    """The detail of the selected entry on two tabs: its state (the page
    that `DetailPane` is), and the folder passwords of its root."""

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)

        self.bar = widgets.frame("", "tabBar")
        bar = QHBoxLayout(self.bar)
        bar.setContentsMargins(theme.MARGIN - 14, 0, theme.MARGIN, 0)
        bar.setSpacing(0)
        self.state_tab = TabButton(t("gui.books.tab.state"))
        self.passwords_tab = TabButton(t("gui.books.tab.folder"))
        self._tabs = QButtonGroup(self)
        for tab in (self.state_tab, self.passwords_tab):
            self._tabs.addButton(tab)
            bar.addWidget(tab)
        bar.addStretch(1)
        column.addWidget(self.bar)

        self.pages = QStackedWidget()
        self.state = DetailPane()
        self.passwords = FolderPasswordsTab()
        self.pages.addWidget(self.state)
        self.pages.addWidget(self.passwords)
        column.addWidget(self.pages, 1)

        self.state_tab.clicked.connect(lambda: self._show(self.state_tab))
        self.passwords_tab.clicked.connect(lambda: self._show(self.passwords_tab))
        self.passwords.badge_changed.connect(self.passwords_tab.set_badge)
        self._show(self.state_tab)
        self.bar.hide()

    def _show(self, tab: TabButton) -> None:
        tab.setChecked(True)
        on_passwords = tab is self.passwords_tab
        self.pages.setCurrentWidget(self.passwords if on_passwords else self.state)

    def refresh(
        self,
        entry: Optional[vm.QueueEntry],
        refusal: str = "",
        open_failed: str = "",
        overview: Optional[OverviewView] = None,
    ) -> None:
        """Show `entry` on both tabs (see `DetailPane.refresh`). The tab
        that is open stays open from one entry to the next; without an
        entry there are no tabs."""
        self.state.refresh(entry, refusal, open_failed, overview)
        self.passwords.show_entry(entry.id if entry is not None else None)
        tabbed = entry is not None and self.passwords.is_bound()
        self.bar.setVisible(tabbed)
        if not tabbed:
            self._show(self.state_tab)
