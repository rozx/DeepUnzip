"""
The entry point of the graphical program (`deepunzip-gui`).
图形界面程序的入口（`deepunzip-gui`）。

This module imports nothing from the graphical toolkit until `main` has
found that it is installed: without it `main` prints one line that names the
optional `gui` group and returns 2 (design D14).
"""

import sys
from typing import Optional, Sequence

from deepunzip.gui.settings import SettingsController
from deepunzip.modules import i18n

# Exit code when the graphical toolkit is not installed.
EXIT_NO_TOOLKIT = 2


def toolkit_missing() -> bool:
    """True when PySide6 is not installed. An installed PySide6 that fails
    to load says why itself."""
    try:
        import PySide6.QtWidgets  # noqa: F401
    except ModuleNotFoundError as missing:
        if (missing.name or "").split(".")[0] not in ("PySide6", "shiboken6"):
            raise
        return True
    return False


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Start the window. `argv` are the program's arguments without its
    name: folders and files to put in the queue. Nothing starts by itself."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    # The saved choices of the Settings page, read once.
    settings = SettingsController()
    # Once, before the first view is built: views translate when they are
    # built. The saved language comes after DEEPUNZIP_LANG.
    i18n.set_language(i18n.resolve_language(saved=settings.language))
    if toolkit_missing():
        print(i18n.t("gui.missing_toolkit"), file=sys.stderr)
        return EXIT_NO_TOOLKIT
    return _run(arguments, settings)


def _run(arguments: Sequence[str], settings: SettingsController) -> int:
    from deepunzip.gui.bridge import QtThreads
    from deepunzip.gui.controller import Controller
    from deepunzip.gui.views.application import create_application
    from deepunzip.gui.views.main_window import MainWindow
    from deepunzip.gui.views.rules_page import add_rules_page
    from deepunzip.gui.views.services import system_services
    from deepunzip.gui.views.settings_page import add_settings_page

    app = create_application([sys.argv[0], *arguments])
    threads = QtThreads()
    services = system_services()
    # The deletion mode is asked when each entry starts.
    controller = Controller(threads=threads, recycle_bin=settings.recycle_bin)
    # The window brings Tasks and Global passwords; the rail orders the pages.
    window = MainWindow(controller, services)
    add_rules_page(window, services)
    add_settings_page(window, settings, services)
    # Qt has taken its own options out of the arguments; the rest are paths.
    paths = [str(argument) for argument in app.arguments()[1:]]
    if paths:
        window.add_paths(paths)
    # macOS: a drop on the app icon, before or after the window is there.
    app.on_file_open(window.add_paths)
    window.show()
    code = int(app.exec())
    # The window closes only when no batch runs, so this does not wait long.
    threads.join()
    return code


if __name__ == "__main__":
    sys.exit(main())
