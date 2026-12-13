"""
The Tasks page: the top bar, the queue column and the detail pane, or the
drop area while the queue is empty.
任务页：顶栏、队列栏和详情面板；队列为空时显示拖放区域。
"""

from typing import Optional, Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
)

from deepunzip.gui import theme
from deepunzip.gui import view_model as vm
from deepunzip.gui.bridge import QtBackground
from deepunzip.gui.controller import Controller
from deepunzip.gui.overview import Overviews
from deepunzip.gui.views import widgets
from deepunzip.gui.views.detail import EntryTabs
from deepunzip.gui.views.queue_list import QueueList
from deepunzip.gui.views.services import Services, app_icon_path
from deepunzip.modules.i18n import t


def _icon(size: int) -> QLabel:
    """The app icon. It is pixel art, so it is scaled without smoothing."""
    widget = QLabel()
    widget.setFixedSize(size, size)
    path = app_icon_path()
    if path is None:
        return widget
    screen = QGuiApplication.primaryScreen()
    ratio = float(screen.devicePixelRatio()) if screen is not None else 1.0
    pixels = int(size * ratio)
    pixmap = QPixmap(path).scaled(
        pixels,
        pixels,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )
    pixmap.setDevicePixelRatio(ratio)
    widget.setPixmap(pixmap)
    return widget


class EmptyState(QFrame):
    """The queue is empty: a large area to drop folders on."""

    add_folder = Signal()
    add_files = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(theme.MARGIN, theme.MARGIN, theme.MARGIN, theme.MARGIN)
        self.drop = widgets.frame("", "dropArea")
        outer.addWidget(self.drop)

        column = QVBoxLayout(self.drop)
        column.setSpacing(theme.SPACING)
        column.addStretch(1)
        centre = Qt.AlignmentFlag.AlignHCenter
        column.addWidget(_icon(theme.ICON_SIZE), 0, centre)
        column.addSpacing(8)
        self.title = widgets.label(t("gui.empty.title"), "title")
        column.addWidget(self.title, 0, centre)
        self.text = widgets.label(t("gui.empty.text"), "secondary")
        column.addWidget(self.text, 0, centre)
        column.addSpacing(theme.SPACING)
        buttons = QHBoxLayout()
        buttons.setSpacing(theme.SPACING)
        buttons.addStretch(1)
        self.folder_button = widgets.button(t("gui.add.folder"), "primary")
        self.folder_button.clicked.connect(self.add_folder)
        self.files_button = widgets.button(t("gui.add.files"))
        self.files_button.clicked.connect(self.add_files)
        buttons.addWidget(self.folder_button)
        buttons.addWidget(self.files_button)
        buttons.addStretch(1)
        column.addLayout(buttons)
        column.addStretch(1)

    def set_dragging(self, dragging: bool) -> None:
        widgets.restyle(self.drop, dragging=dragging)


class TopBar(QFrame):
    """Adding on the left; the batch's state and controls on the right."""

    add_folder = Signal()
    add_files = Signal()
    start = Signal()
    pause = Signal()
    resume = Signal()
    cancel = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("topBar")
        row = QHBoxLayout(self)
        row.setContentsMargins(theme.MARGIN, 14, theme.MARGIN, 14)
        row.setSpacing(8)
        self.folder_button = widgets.button(t("gui.add.folder"))
        self.files_button = widgets.button(t("gui.add.files"))
        self.hint = widgets.ElidedLabel(t("gui.add.hint"), role="hint")
        self.batch_text = widgets.label(tone="accent")
        self.pause_button = widgets.button(
            t("gui.action.pause"), tip=t("gui.action.pause.tip")
        )
        self.resume_button = widgets.button(t("gui.action.resume"), "primary")
        self.cancel_button = widgets.button(
            t("gui.action.cancel"), tip=t("gui.action.cancel.tip")
        )
        self.start_button = widgets.button(
            t("gui.action.start"), "primary", t("gui.action.start.tip")
        )
        row.addWidget(self.folder_button)
        row.addWidget(self.files_button)
        row.addSpacing(8)
        row.addWidget(self.hint, 1)
        for widget in (
            self.batch_text,
            self.pause_button,
            self.resume_button,
            self.cancel_button,
            self.start_button,
        ):
            row.addWidget(widget)
        self.folder_button.clicked.connect(self.add_folder)
        self.files_button.clicked.connect(self.add_files)
        self.start_button.clicked.connect(self.start)
        self.pause_button.clicked.connect(self.pause)
        self.resume_button.clicked.connect(self.resume)
        self.cancel_button.clicked.connect(self.cancel)

    def refresh(self, batch: vm.BatchView) -> None:
        running = batch.state is not vm.BatchState.IDLE
        self.batch_text.setText(batch.text)
        self.batch_text.setVisible(running)
        # The hint gives its place to the batch's text.
        self.hint.set_full_text("" if running else t("gui.add.hint"))
        if batch.waiting:
            self.start_button.setText(t("gui.action.start_count", count=batch.waiting))
        else:
            self.start_button.setText(t("gui.action.start"))
        self.start_button.setVisible(not running)
        self.start_button.setEnabled(batch.can_start)
        self.pause_button.setVisible(running and not batch.can_resume)
        self.pause_button.setEnabled(batch.can_pause)
        self.resume_button.setVisible(batch.can_resume)
        self.cancel_button.setVisible(running)
        self.cancel_button.setEnabled(batch.can_cancel)


class TasksPage(QFrame):
    """Renders the controller's queue and batch, and forwards the clicks."""

    def __init__(self, controller: Controller, services: Services) -> None:
        super().__init__()
        self.setObjectName("page")
        self._controller = controller
        self._services = services
        # What only the screen knows: the selected entry, why the output
        # folder chosen last for an entry was refused, and that an entry's
        # output folder could not be opened.
        self._selected: Optional[int] = None
        self._refusal: tuple[Optional[int], str] = (None, "")
        self._open_failed: tuple[Optional[int], str] = (None, "")

        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.top = TopBar()
        column.addWidget(self.top)

        # Paths that were not added because they do not exist.
        self.notice = widgets.frame()
        around = QVBoxLayout(self.notice)
        around.setContentsMargins(theme.MARGIN, theme.SPACING, theme.MARGIN, 0)
        strip = widgets.frame("", "notice")
        around.addWidget(strip)
        notice = QHBoxLayout(strip)
        notice.setContentsMargins(14, 2, 2, 2)
        self.notice_text = widgets.label(wrap=True)
        notice.addWidget(self.notice_text, 1)
        self.notice_close = widgets.button("×", "remove")
        self.notice_close.clicked.connect(lambda: self._show_problems(()))
        notice.addWidget(self.notice_close)
        column.addWidget(self.notice)
        self.notice.hide()

        self.body = QStackedWidget()
        column.addWidget(self.body, 1)
        self.empty = EmptyState()
        self.body.addWidget(self.empty)

        split = widgets.frame()
        row = QHBoxLayout(split)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        queue_column = widgets.frame("", "queueColumn")
        queue_column.setFixedWidth(theme.QUEUE_WIDTH)
        queue_layout = QVBoxLayout(queue_column)
        queue_layout.setContentsMargins(0, 16, 0, 0)
        queue_layout.setSpacing(6)
        header = QHBoxLayout()
        header.setContentsMargins(14, 0, 10, 0)
        header.addWidget(widgets.section(t("gui.queue.title")), 1)
        # Removes every entry that is not running; no file is touched.
        self.clear_button = widgets.button(
            t("gui.queue.clear"), "link", t("gui.queue.clear_tip")
        )
        self.clear_button.clicked.connect(lambda: controller.clear())
        header.addWidget(self.clear_button)
        queue_layout.addLayout(header)
        self.queue = QueueList()
        queue_layout.addWidget(self.queue, 1)
        row.addWidget(queue_column)
        # The state page and, on a second tab, the folder passwords.
        self.entry_tabs = EntryTabs()
        self.detail = self.entry_tabs.state
        row.addWidget(self.entry_tabs, 1)
        self.body.addWidget(split)
        self._split = split

        for add_folder in (self.top.add_folder, self.empty.add_folder):
            add_folder.connect(self._add_folder)
        for add_files in (self.top.add_files, self.empty.add_files):
            add_files.connect(self._add_files)
        self.top.start.connect(lambda: controller.start())
        self.top.pause.connect(lambda: controller.pause())
        self.top.resume.connect(lambda: controller.resume())
        self.top.cancel.connect(lambda: controller.cancel())
        self.queue.selected.connect(self.select)
        self.queue.remove_requested.connect(
            lambda entry_id: controller.remove(entry_id)
        )
        self.detail.remove.connect(lambda entry_id: controller.remove(entry_id))
        self.detail.change_output.connect(self._change_output)
        self.detail.reset_output.connect(
            lambda entry_id: self._set_output(entry_id, None)
        )
        self.detail.open_output.connect(self._open_output)
        self.detail.requeue.connect(self._requeue)

        # What a waiting entry's folder holds, read away from this thread.
        self.overviews = Overviews(controller, QtBackground())
        self.overviews.subscribe(self._render_detail)
        controller.subscribe(self._on_change)
        self._render_all()

    # ---------- what the user does ----------

    def add_paths(self, paths: Sequence[str]) -> None:
        """Queue folders and files manually (a drop or chooser). Nothing starts."""
        added = self._controller.add_paths(list(paths))
        self._show_problems(added.problems)
        if added.entry_ids:
            self.select(added.entry_ids[0])

    def open_external_paths(
        self, paths: Sequence[str], *, launched: bool = False
    ) -> None:
        """Queue paths opened from the OS, starting automatically when enabled."""
        added = self._controller.open_external_paths(list(paths), launched=launched)
        self._show_problems(added.problems)
        if added.entry_ids:
            self.select(added.entry_ids[0])

    def select(self, entry_id: int) -> None:
        self._selected = entry_id
        self._render_all()

    def set_dragging(self, dragging: bool) -> None:
        self.empty.set_dragging(dragging)

    def _add_folder(self) -> None:
        folder = self._services.choose_folder(self, t("gui.add.choose_folder"), "")
        if folder:
            self.add_paths([folder])

    def _add_files(self) -> None:
        files = self._services.choose_files(self, t("gui.add.choose_files"))
        if files:
            self.add_paths(files)

    def _change_output(self, entry_id: int) -> None:
        entry = self._controller.entry(entry_id)
        if entry is None:
            return
        title = t("gui.entry.choose_output")
        folder = self._services.choose_folder(self, title, entry.root)
        if folder:
            self._set_output(entry_id, folder)

    def _set_output(self, entry_id: int, folder: Optional[str]) -> None:
        entry = self._controller.entry(entry_id)
        if entry is None or not entry.is_waiting:
            return  # it started while the chooser was open
        refusal = self._controller.set_output(entry_id, folder)
        self._refusal = (entry_id, refusal or "")
        self._render_detail()

    def _open_output(self, entry_id: int) -> None:
        entry = self._controller.entry(entry_id)
        if entry is None or entry.result is None:
            return
        folder = entry.result.output_dir
        opened = self._services.open_folder(folder)
        text = "" if opened else t("gui.result.open_failed", path=folder)
        self._open_failed = (entry_id, text)
        self._render_detail()

    def _requeue(self, entry_id: int) -> None:
        added = self._controller.requeue(entry_id)
        self._show_problems(added.problems)
        if added.entry_ids:
            self.select(added.entry_ids[0])

    def _show_problems(self, problems: Sequence[str]) -> None:
        self.notice_text.setText(widgets.breakable("\n".join(problems)))
        self.notice.setVisible(bool(problems))

    # ---------- rendering ----------

    def _on_change(self, change: vm.Change) -> None:
        if change.kind in ("queue", "entry"):
            self._render_all()
        elif change.kind == "batch":
            batch = self._controller.batch_view()
            self.top.refresh(batch)
            self.clear_button.setEnabled(batch.can_clear)

    def _render_all(self) -> None:
        entries = self._controller.entries
        known = [entry.id for entry in entries]
        if self._selected not in known:
            self._selected = known[0] if known else None
        self.top.setVisible(bool(entries))
        batch = self._controller.batch_view()
        self.top.refresh(batch)
        self.clear_button.setEnabled(batch.can_clear)
        self.body.setCurrentWidget(self._split if entries else self.empty)
        self.queue.refresh(entries, self._selected)
        self._render_detail()

    def _render_detail(self) -> None:
        entry = None
        if self._selected is not None:
            entry = self._controller.entry(self._selected)

        def about(note: tuple[Optional[int], str]) -> str:
            return note[1] if entry is not None and entry.id == note[0] else ""

        overview = self.overviews.view(entry.id) if entry is not None else None
        self.entry_tabs.refresh(
            entry, about(self._refusal), about(self._open_failed), overview
        )
