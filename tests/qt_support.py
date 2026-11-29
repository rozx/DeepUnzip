"""Helpers shared by the tests that need the graphical toolkit.

Import this module only after `pytest.importorskip("PySide6")`. There is one
application object per process, on the offscreen platform: no test ever opens
a window on the screen. Tests do not sleep and do not depend on timing: they
process events until a condition holds, with a generous timeout.
"""

import os
import time

# Before the first application object, whatever the environment says.
os.environ["QT_QPA_PLATFORM"] = "offscreen"
# On Windows the offscreen platform reads fonts only from QT_QPA_FONTDIR (by
# default a folder the toolkit does not ship), finds none, and measures text
# with a fallback almost twice as wide as a real font: give it the system's.
if os.name == "nt" and "QT_QPA_FONTDIR" not in os.environ:
    _fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    if os.path.isdir(_fonts):
        os.environ["QT_QPA_FONTDIR"] = _fonts

from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from deepunzip.gui import theme  # noqa: E402
from deepunzip.gui.views.application import Application  # noqa: E402
from deepunzip.gui.views.services import Services  # noqa: E402

TIMEOUT = 20


def application():
    """The one application of the test process."""
    app = QApplication.instance()
    if app is None:
        app = Application(["deepunzip-tests"])
        app.setQuitOnLastWindowClosed(False)
        app.setStyleSheet(theme.style_sheet())
    return app


def process_until(done, timeout=TIMEOUT):
    """Run the event loop until `done()` holds."""
    deadline = time.monotonic() + timeout
    while not done():
        assert time.monotonic() < deadline, "timed out waiting for the window"
        QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)


def process_events():
    """Deliver what is queued now, including deferred deletions."""
    QCoreApplication.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class Recorder:
    """Services that open nothing and remember what they were asked."""

    def __init__(self, folder="", files=(), opens=True):
        self.folder = folder
        self.files = list(files)
        self.opens = opens
        self.urls = []
        self.folders = []
        self.asked = []

    def services(self):
        def choose_folder(parent, title, start):
            self.asked.append(("folder", title, start))
            return self.folder

        def choose_files(parent, title):
            self.asked.append(("files", title))
            return list(self.files)

        def open_url(url):
            self.urls.append(url)
            return True

        def open_folder(path):
            self.folders.append(path)
            return self.opens

        return Services(choose_folder, choose_files, open_url, open_folder)
