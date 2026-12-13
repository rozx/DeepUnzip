"""
The Settings page: the language, what happens to extracted originals, and
About.
设置页：语言、已解压原文件的处理方式，以及“关于”。

The page renders `SettingsController.view()` and forwards what is pressed.
Which choice is stored, when the question about permanent deletion is open
and what every text says are the controller's (`deepunzip/gui/settings.py`).
"""

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from deepunzip.gui import file_associations as fa
from deepunzip.gui import theme
from deepunzip.gui.settings import (
    Choice,
    DefaultArchiverView,
    FormatStatusView,
    Link,
    SettingsController,
    SettingsView,
)
from deepunzip.gui.views import rail, widgets
from deepunzip.gui.views.dialogs import QUESTION_MODALITY, _Dialog
from deepunzip.gui.views.main_window import MainWindow
from deepunzip.gui.views.services import Services
from deepunzip.modules.i18n import t

# The language choices stand in rows of this many.
LANGUAGE_COLUMNS = 3
# The default-archiver format rows stand in rows of this many.
FORMAT_COLUMNS = 2
_STATUS_TONES = {
    fa.STATUS_DEFAULT: "success",
    fa.STATUS_PARTIAL: "warning",
    fa.STATUS_OTHER: "secondary",
}


class ConfirmDeletionDialog(_Dialog):
    """Asks before permanent deletion is stored; closing it is the answer no.

    Like the engine's questions it does not block its window: Pause, Cancel
    and the close button stay usable while a batch runs. The controller
    takes whatever is pressed meanwhile.
    """

    confirmed = Signal()
    declined = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, t("gui.settings.originals"))
        self._settled = False
        self.setWindowModality(QUESTION_MODALITY)
        self.column.addWidget(
            widgets.label(t("gui.settings.confirm.title"), "heading", wrap=True)
        )
        self.column.addWidget(
            widgets.label(t("gui.settings.confirm.text"), "secondary", wrap=True)
        )
        buttons = self.add_buttons()
        self.confirm_button = widgets.button(t("gui.settings.originals.permanent"))
        self.keep_button = widgets.button(t("gui.settings.confirm.keep"), "primary")
        self.keep_button.setDefault(True)
        buttons.addWidget(self.confirm_button)
        buttons.addStretch(1)
        buttons.addWidget(self.keep_button)
        self.confirm_button.clicked.connect(self._confirm)
        self.keep_button.clicked.connect(self.reject)

    def close_settled(self) -> None:
        """Close without reporting anything: the question is gone."""
        self._settled = True
        self.close()

    def _confirm(self) -> None:
        if self._settled:
            return
        self._settled = True
        self.accept()
        self.confirmed.emit()

    def reject(self) -> None:
        # Escape and the close button end here.
        first = not self._settled
        self._settled = True
        super().reject()
        if first:
            self.declined.emit()


class SettingsPage(QFrame):
    """Renders the settings controller's view, and forwards the clicks."""

    def __init__(self, settings: SettingsController, services: Services) -> None:
        super().__init__()
        self.setObjectName("page")
        self._settings = settings
        self._services = services
        self._confirmation: Optional[ConfirmDeletionDialog] = None
        view = settings.view()

        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(theme.MARGIN, 20, theme.MARGIN, theme.MARGIN)
        column.setSpacing(theme.SPACING)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(widgets.scroll(content))

        column.addWidget(widgets.label(t("gui.nav.settings"), "title"))

        # Choices that could not be saved.
        self.notice = widgets.frame("", "notice")
        notice = QHBoxLayout(self.notice)
        notice.setContentsMargins(14, 8, 14, 8)
        self.notice_text = widgets.label(wrap=True)
        notice.addWidget(self.notice_text, 1)
        column.addWidget(self.notice)

        # ---------- language ----------
        card, layout = widgets.card()
        layout.addWidget(widgets.section(t("gui.settings.language")))
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(theme.SPACING_LARGE)
        grid.setVerticalSpacing(0)
        self._languages = QButtonGroup(self)
        self.language_buttons: dict[str, QRadioButton] = {}
        for index, choice in enumerate(view.languages):
            self.language_buttons[choice.value] = self._language_choice(choice)
            grid.addWidget(
                self.language_buttons[choice.value],
                index // LANGUAGE_COLUMNS,
                index % LANGUAGE_COLUMNS,
            )
        grid.setColumnStretch(LANGUAGE_COLUMNS, 1)
        layout.addLayout(grid)
        self.language_notes = widgets.label(role="small", wrap=True)
        layout.addWidget(self.language_notes)
        column.addWidget(card)

        # ---------- extracted originals ----------
        card, layout = widgets.card()
        layout.addWidget(widgets.section(t("gui.settings.originals")))
        self._deletion = QButtonGroup(self)
        self.recycle_button = self._choice(
            t("gui.settings.originals.recycle"), self._deletion
        )
        self.permanent_button = self._choice(
            t("gui.settings.originals.permanent"), self._deletion
        )
        self.recycle_button.clicked.connect(
            lambda: self._settings.choose_deletion(False)
        )
        self.permanent_button.clicked.connect(
            lambda: self._settings.choose_deletion(True)
        )
        choices = QVBoxLayout()
        choices.setSpacing(0)
        choices.addWidget(self.recycle_button)
        choices.addWidget(self.permanent_button)
        layout.addLayout(choices)
        layout.addWidget(
            widgets.label(t("gui.settings.originals.note"), "small", wrap=True)
        )
        column.addWidget(card)

        # ---------- where extracted files go ----------
        card, layout = widgets.card()
        layout.addWidget(widgets.section(t("gui.settings.output")))
        self._output = QButtonGroup(self)
        self.output_inside_button = self._choice(
            t("gui.settings.output.inside"), self._output
        )
        self.output_folder_button = self._choice(
            t("gui.settings.output.folder"), self._output
        )
        self.output_inside_button.clicked.connect(
            lambda: self._settings.choose_output_inside()
        )
        self.output_folder_button.clicked.connect(self._pick_output_folder)
        output = QVBoxLayout()
        output.setSpacing(0)
        output.addWidget(self.output_inside_button)
        output.addWidget(self.output_folder_button)
        layout.addLayout(output)
        row = QHBoxLayout()
        row.setSpacing(theme.SPACING)
        self.output_folder = widgets.ElidedLabel(role="path")
        row.addWidget(self.output_folder, 1)
        self.output_change_button = widgets.button(t("gui.settings.output.change"))
        self.output_change_button.clicked.connect(self._pick_output_folder)
        row.addWidget(self.output_change_button)
        layout.addLayout(row)
        layout.addWidget(
            widgets.label(t("gui.settings.output.note"), "small", wrap=True)
        )
        column.addWidget(card)

        # ---------- opening archives & default archiver ----------
        card, layout = widgets.card()
        layout.addWidget(widgets.section(t("gui.settings.open")))
        self.auto_extract_checkbox = self._checkbox(t("gui.settings.open.auto_extract"))
        self.auto_close_checkbox = self._checkbox(t("gui.settings.open.auto_close"))
        self.auto_extract_checkbox.clicked.connect(
            lambda checked: self._settings.choose_auto_extract(bool(checked))
        )
        self.auto_close_checkbox.clicked.connect(
            lambda checked: self._settings.choose_auto_close(bool(checked))
        )
        quick_open = QVBoxLayout()
        quick_open.setSpacing(0)
        quick_open.addWidget(self.auto_extract_checkbox)
        quick_open.addWidget(self.auto_close_checkbox)
        layout.addLayout(quick_open)
        layout.addWidget(widgets.label(t("gui.settings.open.note"), "small", wrap=True))
        layout.addSpacing(6)
        layout.addWidget(widgets.section(t("gui.settings.default_app")))
        self.default_summary = widgets.label(role="secondary", wrap=True)
        layout.addWidget(self.default_summary)

        formats_grid = QGridLayout()
        formats_grid.setContentsMargins(0, 0, 0, 0)
        formats_grid.setHorizontalSpacing(theme.SPACING_LARGE)
        formats_grid.setVerticalSpacing(2)
        self.format_checkboxes: dict[str, QCheckBox] = {}
        self.format_statuses: dict[str, QLabel] = {}
        for index, fmt in enumerate(view.default_archiver.formats):
            cell = self._format_cell(fmt)
            formats_grid.addWidget(
                cell, index // FORMAT_COLUMNS, index % FORMAT_COLUMNS
            )
        formats_grid.setColumnStretch(FORMAT_COLUMNS, 1)
        layout.addLayout(formats_grid)

        actions = widgets.FlowRow(theme.SPACING)
        self.select_all_button = widgets.button(
            t("gui.settings.default_app.select_all")
        )
        self.select_all_button.clicked.connect(self._settings.toggle_select_all)
        self.set_default_button = widgets.button(
            t("gui.settings.default_app.set"), "primary"
        )
        self.set_default_button.clicked.connect(self._apply_default_archiver)
        self.unset_default_button = widgets.button(t("gui.settings.default_app.unset"))
        self.unset_default_button.clicked.connect(self._unset_default_archiver)
        self.windows_settings_button = widgets.button(
            t("gui.settings.default_app.open_windows")
        )
        self.windows_settings_button.clicked.connect(self._open_windows_default_apps)
        self.refresh_default_button = widgets.button(
            t("gui.settings.default_app.refresh")
        )
        self.refresh_default_button.clicked.connect(self._settings.refresh_associations)
        for btn in (
            self.set_default_button,
            self.unset_default_button,
            self.select_all_button,
            self.windows_settings_button,
            self.refresh_default_button,
        ):
            actions.addWidget(btn)
        layout.addLayout(actions)

        self.default_feedback = widgets.label(wrap=True)
        layout.addWidget(self.default_feedback)
        self.default_note = widgets.label(role="small", wrap=True)
        layout.addWidget(self.default_note)
        column.addWidget(card)

        # ---------- about ----------
        card, layout = widgets.card()
        layout.addWidget(widgets.section(t("gui.settings.about")))
        self.product = widgets.label(role="heading")
        self.author = widgets.label(role="secondary")
        self.seven_zip = widgets.label(role="secondary")
        layout.addWidget(self.product)
        layout.addWidget(self.author)
        layout.addWidget(self.seven_zip)
        layout.addSpacing(4)
        layout.addWidget(widgets.section(t("gui.settings.about.folder")))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.folder = widgets.ElidedLabel(role="path")
        row.addWidget(self.folder, 1)
        self.open_folder_button = widgets.button(t("gui.settings.about.open_folder"))
        self.open_folder_button.clicked.connect(self._open_folder)
        row.addWidget(self.open_folder_button)
        layout.addLayout(row)
        self.folder_note = widgets.label(role="small", wrap=True)
        layout.addWidget(self.folder_note)
        self.open_failed = widgets.label(tone="warning", wrap=True)
        layout.addWidget(self.open_failed)
        link_row = QHBoxLayout()
        link_row.setContentsMargins(0, 0, 0, 0)
        link_row.setSpacing(0)
        self.link_buttons = [self._link(link) for link in view.about.links]
        for link_button in self.link_buttons:
            link_row.addWidget(link_button)
        link_row.addStretch(1)
        layout.addLayout(link_row)
        column.addWidget(card)
        column.addStretch(1)

        settings.subscribe(self.refresh)
        self._render(view)

    def _pick_output_folder(self) -> None:
        """Ask for the folder; the controller decides what a cancel means."""
        folder = self._services.choose_folder(
            self, t("gui.settings.output.dialog"), self._settings.output_folder or ""
        )
        self._settings.picked_output_folder(folder)

    @staticmethod
    def _choice(text: str, group: QButtonGroup) -> QRadioButton:
        button = QRadioButton(text)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        group.addButton(button)
        return button

    @staticmethod
    def _checkbox(text: str) -> QCheckBox:
        box = QCheckBox(text)
        box.setCursor(Qt.CursorShape.PointingHandCursor)
        return box

    def _format_cell(self, fmt: FormatStatusView) -> QWidget:
        cell = widgets.frame()
        row = QHBoxLayout(cell)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        box = self._checkbox(fmt.label)
        box.clicked.connect(
            lambda checked, fid=fmt.id: self._settings.toggle_format(fid, bool(checked))
        )
        status = widgets.label(fmt.status_text, "small", tone=_STATUS_TONES[fmt.status])
        row.addWidget(box)
        row.addWidget(status)
        row.addStretch(1)
        self.format_checkboxes[fmt.id] = box
        self.format_statuses[fmt.id] = status
        return cell

    def _language_choice(self, choice: Choice) -> QRadioButton:
        button = self._choice(choice.text, self._languages)
        button.clicked.connect(lambda: self._settings.choose_language(choice.value))
        return button

    def _link(self, link: Link) -> QPushButton:
        button = widgets.button(link.text, "link", link.tip)
        button.clicked.connect(lambda: self._services.open_url(link.url))
        return button

    # ---------- what the user does ----------

    def on_activated(self) -> None:
        """Refresh OS default-archiver status when shown or returning to the window."""
        self._settings.refresh_associations()

    def _apply_default_archiver(self) -> None:
        url = self._settings.apply_default_archiver()
        if url:
            self._services.open_url(url)

    def _unset_default_archiver(self) -> None:
        url = self._settings.unset_default_archiver()
        if url:
            self._services.open_url(url)

    def _open_windows_default_apps(self) -> None:
        url = self._settings.view().default_archiver.system_settings_url
        if url:
            self._services.open_url(url)

    def _open_folder(self) -> None:
        folder = self._settings.view().about.folder
        self._settings.folder_opened(bool(self._services.open_folder(folder)))

    # ---------- rendering ----------

    def confirmation(self) -> Optional[ConfirmDeletionDialog]:
        """The open question about permanent deletion, if there is one."""
        return self._confirmation

    def refresh(self) -> None:
        self._render(self._settings.view())

    def _render(self, view: SettingsView) -> None:
        # A pressed choice is checked by Qt at once; what is shown is what
        # the controller has, so the choices are set again every time.
        chosen = self.language_buttons.get(view.language)
        if chosen is not None:
            chosen.setChecked(True)
        stored = self.permanent_button if view.permanent_delete else self.recycle_button
        stored.setChecked(True)
        output = (
            self.output_inside_button
            if view.output_inside
            else self.output_folder_button
        )
        output.setChecked(True)
        self.output_folder.set_full_text(view.output_folder)
        for widget in (self.output_folder, self.output_change_button):
            widget.setVisible(not view.output_inside)
        self.auto_extract_checkbox.setChecked(view.auto_extract_on_open)
        self.auto_close_checkbox.setChecked(view.auto_close_after_extract)
        self.auto_close_checkbox.setEnabled(view.auto_extract_on_open)
        self._render_default_archiver(view.default_archiver)
        self.language_notes.setText("\n".join(view.language_notes))
        self.notice_text.setText(widgets.breakable(view.save_error))
        self.notice.setVisible(bool(view.save_error))

        about = view.about
        self.product.setText(about.product)
        self.author.setText(about.author)
        self.seven_zip.setText(about.seven_zip)
        self.seven_zip.setVisible(bool(about.seven_zip))
        self.folder.set_full_text(about.folder)
        self.folder_note.setText(about.folder_note)
        self.open_failed.setText(widgets.breakable(about.open_failed))
        self.open_failed.setVisible(bool(about.open_failed))
        self._sync_confirmation(view.confirming)

    def _render_default_archiver(self, assoc: DefaultArchiverView) -> None:
        self.default_summary.setText(assoc.summary)
        for fmt in assoc.formats:
            box = self.format_checkboxes[fmt.id]
            box.setChecked(fmt.selected)
            box.setEnabled(assoc.available)
            status = self.format_statuses[fmt.id]
            status.setText(fmt.status_text)
            widgets.restyle(status, tone=_STATUS_TONES.get(fmt.status, "secondary"))
        self.select_all_button.setText(
            t(
                "gui.settings.default_app.clear_selection"
                if assoc.all_selected
                else "gui.settings.default_app.select_all"
            )
        )
        self.select_all_button.setEnabled(assoc.available)
        self.set_default_button.setEnabled(assoc.can_set)
        self.unset_default_button.setEnabled(assoc.can_unset)
        self.windows_settings_button.setVisible(bool(assoc.system_settings_url))
        self.default_feedback.setText(widgets.breakable(assoc.feedback))
        widgets.restyle(self.default_feedback, tone=assoc.feedback_tone)
        self.default_feedback.setVisible(bool(assoc.feedback))
        self.default_note.setText(assoc.note)
        self.default_note.setVisible(bool(assoc.note))

    def _sync_confirmation(self, confirming: bool) -> None:
        """Show the question while the controller has it open, and only
        then."""
        dialog = self._confirmation
        if confirming and dialog is None:
            dialog = ConfirmDeletionDialog(self.window())
            dialog.confirmed.connect(self._settings.confirm_permanent_delete)
            dialog.declined.connect(self._settings.cancel_permanent_delete)
            dialog.finished.connect(self._forget_confirmation)
            self._confirmation = dialog
            # Not `open()`: that would make it block the window.
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()
        elif not confirming and dialog is not None:
            dialog.close_settled()

    def _forget_confirmation(self) -> None:
        dialog, self._confirmation = self._confirmation, None
        if dialog is not None:
            dialog.deleteLater()


def add_settings_page(
    window: MainWindow, settings: SettingsController, services: Services
) -> SettingsPage:
    """Add the Settings page to `window`, at its place in the rail."""
    page = SettingsPage(settings, services)
    window.add_page(t("gui.nav.settings"), page, rail.ORDER_SETTINGS, "settings")
    return page
