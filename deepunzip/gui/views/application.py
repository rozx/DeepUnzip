"""
The Qt application object: the theme, Qt's own translation, and the
file-open events of macOS.
Qt 应用对象：主题、Qt 自带的翻译，以及 macOS 的打开文件事件。
"""

from typing import Callable, Optional, Sequence

from PySide6.QtCore import QEvent, QLibraryInfo, Qt, QTranslator
from PySide6.QtGui import QFileOpenEvent, QIcon
from PySide6.QtWidgets import QApplication

from deepunzip.gui import theme
from deepunzip.gui.views.services import app_icon_path
from deepunzip.modules.i18n import get_language, t

# The name of Qt's translation for each language of the catalog. English is
# the language Qt's texts are written in.
QT_TRANSLATIONS = {"zh": "zh_CN", "zh-TW": "zh_TW", "ja": "ja", "ko": "ko"}


class Application(QApplication):
    """Hands the paths of file-open events to the window.

    This is how macOS delivers a drop on the app icon. Paths that arrive
    before the window listens are kept for it.
    """

    def __init__(self, argv: Sequence[str]) -> None:
        super().__init__(list(argv))
        self._listener: Optional[Callable[[Sequence[str]], None]] = None
        self._early: list[str] = []

    def take_early_files(self) -> list[str]:
        """Return and clear file-open paths that arrived before listening."""
        early, self._early = self._early, []
        return early

    def on_file_open(self, listener: Callable[[Sequence[str]], None]) -> None:
        self._listener = listener
        early = self.take_early_files()
        if early:
            listener(early)

    def event(self, event: QEvent) -> bool:
        if isinstance(event, QFileOpenEvent):
            path = str(event.file())
            if path and self._listener is not None:
                self._listener([path])
            elif path:
                self._early.append(path)
            return True
        return bool(super().event(event))


def install_qt_translation(app: QApplication, language: str) -> Optional[QTranslator]:
    """Make the texts Qt draws itself (its file dialog, the menu of a text
    field) match `language`. None when Qt ships no translation for it."""
    name = QT_TRANSLATIONS.get(language)
    if name is None:
        return None
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    translator = QTranslator(app)
    if not translator.load(f"qtbase_{name}", folder):
        return None
    app.installTranslator(translator)
    return translator


def apply_look(app: QApplication) -> None:
    """The one look of the program on every platform: the Fusion style under
    the theme's style sheet, and a dark title bar. The theme is drawn and
    measured with Fusion; a platform's own style (windows11 on Windows) draws
    its controls larger."""
    app.setStyle("Fusion")
    app.setStyleSheet(theme.style_sheet())
    # The theme is dark: the title bar the system draws (Windows 11, macOS)
    # follows the system's light setting unless told otherwise.
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)


def create_application(argv: Sequence[str]) -> Application:
    """The application, themed, in the language that is set now."""
    app = Application(argv)
    app.setApplicationName("DeepUnzip")
    app.setApplicationDisplayName(t("product"))
    apply_look(app)
    install_qt_translation(app, get_language())
    icon = app_icon_path()
    if icon is not None:
        app.setWindowIcon(QIcon(icon))
    return app
