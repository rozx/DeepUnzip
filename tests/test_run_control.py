"""Run control: cancel, pause and resume of an extraction.

Design: openspec/changes/archive/2026-11-29-add-run-control/design.md.
The pool tests use the
fake engine from fake_archives.py; the 7-Zip helpers are mocked. The runner
that really stops a child process is tested in test_seven_zip_progress.py.
"""

import os
import threading

import pytest

from deepunzip.modules import archive_utils as au
from deepunzip.modules import seven_zip_progress as szp
from deepunzip.modules.pool_engine import SevenZipEngine
from deepunzip.modules.run_control import ExtractionCancelled, RunControl

WAIT = 10  # seconds; generous, only reached when a test fails


# ------------------------------
# RunControl
# ------------------------------


def test_new_control_is_neither_cancelled_nor_paused():
    control = RunControl()
    assert not control.cancelled
    assert not control.pause_requested
    assert control.wait_if_paused() is False


def test_flags_follow_the_requests():
    control = RunControl()
    control.request_pause()
    assert control.pause_requested
    control.resume()
    assert not control.pause_requested
    control.request_cancel()
    assert control.cancelled


def test_cancellation_is_not_an_ordinary_exception():
    # `except Exception` handlers around 7-Zip calls must not swallow it.
    assert issubclass(ExtractionCancelled, BaseException)
    assert not issubclass(ExtractionCancelled, Exception)


def _waiter(control):
    """Start a thread that waits at a pause point; return (thread, state)."""
    state = {"waiting": threading.Event(), "waited": None}

    def wait():
        state["waited"] = control.wait_if_paused(state["waiting"].set)

    thread = threading.Thread(target=wait, daemon=True)
    thread.start()
    return thread, state


def test_wait_if_paused_returns_on_resume():
    control = RunControl()
    control.request_pause()
    thread, state = _waiter(control)
    assert state["waiting"].wait(WAIT)
    assert thread.is_alive()

    control.resume()

    thread.join(WAIT)
    assert not thread.is_alive()
    assert state["waited"] is True


def test_wait_if_paused_returns_on_cancel():
    control = RunControl()
    control.request_pause()
    thread, state = _waiter(control)
    assert state["waiting"].wait(WAIT)

    control.request_cancel()

    thread.join(WAIT)
    assert not thread.is_alive()
    assert control.cancelled


def test_wait_if_paused_does_not_wait_once_cancelled():
    control = RunControl()
    control.request_pause()
    control.request_cancel()
    announced = []
    assert control.wait_if_paused(lambda: announced.append(1)) is False
    assert announced == []


def test_requests_from_many_threads_are_safe():
    control = RunControl()
    control.request_pause()
    thread, state = _waiter(control)
    assert state["waiting"].wait(WAIT)

    def toggle():
        for _ in range(200):
            control.request_pause()
            control.resume()

    togglers = [threading.Thread(target=toggle) for _ in range(4)]
    for toggler in togglers:
        toggler.start()
    for toggler in togglers:
        toggler.join(WAIT)
    control.resume()

    thread.join(WAIT)
    assert not thread.is_alive()
    assert not control.pause_requested


# ------------------------------
# 7-Zip helpers: every call can be stopped when a control is present
# ------------------------------

LISTING = b"Path = a.7z\nType = 7z\n\n----------\nPath = file.txt\nSize = 3\n"


@pytest.fixture
def runner(monkeypatch):
    """Replace the cancellable runner; the two plain runners must stay unused.

    `state["result"]` is what a call returns: a tuple, an exception to raise,
    or a callable taking the call's arguments.
    """
    state = {"calls": [], "result": (LISTING, b"", 0)}

    def run_cancellable(cmd, control, on_progress=None):
        state["calls"].append((cmd, control, on_progress))
        result = state["result"]
        if callable(result):
            result = result(cmd, control, on_progress)
        if isinstance(result, BaseException):
            raise result
        return result

    def unexpected(*args, **kwargs):
        pytest.fail("a runner that cannot be stopped was used")

    monkeypatch.setattr(szp, "run_cancellable", run_cancellable)
    monkeypatch.setattr(szp, "run_with_progress", unexpected)
    monkeypatch.setattr(au.subprocess, "run", unexpected)
    monkeypatch.setattr(au, "_resolve_seven_zip_path", lambda path: "7z")
    return state


def _file(tmp_path, name="a.7z"):
    path = tmp_path / name
    path.write_bytes(b"x")
    return str(path)


def test_listing_with_a_control_can_be_stopped(runner, tmp_path):
    control = RunControl()
    archive_type, entries, _volumes = au._list_archive_with7z(
        _file(tmp_path), control=control
    )
    assert (archive_type, [entry["name"] for entry in entries]) == ("7z", ["file.txt"])
    ((cmd, used_control, on_progress),) = runner["calls"]
    assert cmd[:3] == ["7z", "l", "-slt"]
    assert used_control is control
    assert on_progress is None


def test_classification_with_a_control_can_be_stopped(runner, tmp_path):
    control = RunControl()
    assert au.is_valid_archive(_file(tmp_path), control=control) is True
    assert au._is_intact_zip_document(_file(tmp_path, "a.docx"), control=control) in (
        True,
        False,
    )
    assert [call[1] for call in runner["calls"]] == [control, control]


@pytest.mark.parametrize("with_progress", [True, False])
def test_extraction_with_a_control_can_be_stopped(runner, tmp_path, with_progress):
    control = RunControl()
    seen = []
    runner["result"] = lambda cmd, control, on_progress: (
        on_progress and on_progress(40),
        (b"Everything is Ok", b"", 0),
    )[1]

    assert au.extractArchiveWith7z(
        _file(tmp_path),
        str(tmp_path / "out"),
        on_progress=seen.append if with_progress else None,
        control=control,
    )

    ((cmd, used_control, on_progress),) = runner["calls"]
    assert used_control is control
    assert ("-bsp2" in cmd) is with_progress
    assert (on_progress is not None) is with_progress
    assert seen == ([40] if with_progress else [])


def test_without_a_control_the_plain_runners_are_called_as_before(
    monkeypatch, tmp_path
):
    """The existing tests replace them with fakes of exactly these signatures."""
    calls = []

    def run(cmd):
        calls.append(("run", cmd[1]))
        return LISTING.decode(), "", 0

    def stream(cmd, on_progress):
        calls.append(("stream", cmd[1]))
        return b"Everything is Ok", b"", 0

    def unexpected(*args, **kwargs):
        pytest.fail("the cancellable runner was used without a control")

    monkeypatch.setattr(au, "_resolve_seven_zip_path", lambda path: "7z")
    monkeypatch.setattr(au, "_run_7z_cmd", run)
    monkeypatch.setattr(szp, "run_with_progress", stream)
    monkeypatch.setattr(szp, "run_cancellable", unexpected)
    archive_path = _file(tmp_path)

    assert au.is_valid_archive(archive_path) is True
    assert au.extractArchiveWith7z(archive_path, str(tmp_path / "out"))
    assert au.extractArchiveWith7z(
        archive_path, str(tmp_path / "out"), on_progress=lambda percent: None
    )

    assert calls == [("run", "l"), ("run", "x"), ("stream", "x")]


def test_cancellation_is_not_mistaken_for_a_file_that_is_no_archive(runner, tmp_path):
    runner["result"] = ExtractionCancelled()
    control = RunControl()

    with pytest.raises(ExtractionCancelled):
        au.is_valid_archive(_file(tmp_path), control=control)
    with pytest.raises(ExtractionCancelled):
        au._is_intact_zip_document(_file(tmp_path, "a.docx"), control=control)


@pytest.mark.parametrize("on_progress", [None, lambda percent: None])
def test_cancellation_is_not_rewrapped_by_extraction(runner, tmp_path, on_progress):
    runner["result"] = ExtractionCancelled()
    control = RunControl()

    with pytest.raises(ExtractionCancelled):
        au._run_extract_cmd(["7z", "x"], on_progress, control)
    with pytest.raises(ExtractionCancelled):
        au.extractArchiveWith7z(
            _file(tmp_path),
            str(tmp_path / "out"),
            on_progress=on_progress,
            control=control,
        )


def _sanitized_fallback(runner, during_copy):
    """First call fails on a path; the second extracts into the temp folder.

    The cancel arrives during that second call (7-Zip is stopped) or after it
    (while the files are copied out of the temporary folder).
    """
    state = {"temp_dir": None}

    def result(cmd, control, on_progress):
        output = next(arg[2:] for arg in cmd if arg.startswith("-o"))
        if len(runner["calls"]) == 1:
            return b"", b"ERROR: Cannot create folder : " + output.encode(), 2
        state["temp_dir"] = output
        for name in ("one.txt", "two.txt"):
            with open(os.path.join(output, name), "w", encoding="utf-8") as handle:
                handle.write(name)
        control.request_cancel()
        return (b"", b"", 0) if during_copy else ExtractionCancelled()

    runner["result"] = result
    return state


@pytest.mark.parametrize("during_copy", [True, False])
def test_cancel_during_the_sanitized_path_fallback_removes_its_temp_folder(
    runner, tmp_path, during_copy
):
    state = _sanitized_fallback(runner, during_copy)
    out = tmp_path / "out"

    with pytest.raises(ExtractionCancelled):
        au.extractArchiveWith7z(_file(tmp_path), str(out), control=RunControl())

    assert len(runner["calls"]) == 2
    assert state["temp_dir"] not in (None, str(out))
    assert not os.path.exists(state["temp_dir"])
    assert os.listdir(out) == []


# ------------------------------
# Engine: the control reaches every 7-Zip call, a cancel is no outcome
# ------------------------------


class Book:
    def __init__(self, passwords=()):
        self.passwords = list(passwords)

    def get_passwords(self):
        return list(self.passwords)

    def add_password(self, password):
        self.passwords.append(password)


def test_engine_passes_its_control_to_every_7zip_call(monkeypatch, tmp_path):
    control = RunControl()
    seen = []

    def record(name, result):
        def call(*args, **kwargs):
            seen.append((name, kwargs.get("control")))
            return result

        return call

    monkeypatch.setattr(au, "is_valid_archive", record("valid", False))
    monkeypatch.setattr(au, "_is_intact_zip_document", record("document", True))
    monkeypatch.setattr(au, "_list_archive_with7z", record("list", ("7z", [], None)))
    monkeypatch.setattr(au, "extractArchiveWith7z", record("extract", True))
    engine = SevenZipEngine(Book(), control=control)

    engine.classify("report.docx")
    engine.probe("x.7z")
    engine.extract("x.7z", str(tmp_path / "out"))

    assert seen == [
        ("valid", control),
        ("document", control),
        ("list", control),
        ("extract", control),
    ]


def test_engine_without_a_control_calls_the_helpers_as_before(monkeypatch, tmp_path):
    """Fakes with fixed signatures, as in the existing tests."""

    def is_valid(path, password="", seven_zip_path=None):
        return False

    def document(path, password="", seven_zip_path=None):
        return True

    def listing(archive_path, password="", seven_zip_path=None):
        return "7z", [], None

    def extract(
        archive_path,
        output_path,
        password="",
        seven_zip_path=None,
        overwrite=True,
        on_progress=None,
    ):
        return True

    monkeypatch.setattr(au, "is_valid_archive", is_valid)
    monkeypatch.setattr(au, "_is_intact_zip_document", document)
    monkeypatch.setattr(au, "_list_archive_with7z", listing)
    monkeypatch.setattr(au, "extractArchiveWith7z", extract)
    engine = SevenZipEngine(Book())

    assert engine.classify("report.docx") == "regular"
    assert engine.probe("x.7z").ok
    assert engine.extract("x.7z", str(tmp_path / "out")).ok


def _cancelled(calls):
    def call(*args, **kwargs):
        calls.append(kwargs.get("password"))
        raise ExtractionCancelled()

    return call


def test_cancelled_classification_is_neither_regular_nor_broken(monkeypatch):
    monkeypatch.setattr(au, "is_valid_archive", _cancelled([]))
    with pytest.raises(ExtractionCancelled):
        SevenZipEngine(Book(), control=RunControl()).classify("inner.7z")


def test_cancelled_extraction_does_not_try_the_next_password(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(au, "extractArchiveWith7z", _cancelled(calls))
    engine = SevenZipEngine(Book(["a", "b"]), control=RunControl())

    with pytest.raises(ExtractionCancelled):
        engine.extract("x.7z", str(tmp_path / "out"))

    assert calls == [""]


def test_cancelled_probe_does_not_try_the_next_password(monkeypatch):
    calls = []
    monkeypatch.setattr(au, "_list_archive_with7z", _cancelled(calls))
    engine = SevenZipEngine(Book(["a", "b"]), control=RunControl())

    with pytest.raises(ExtractionCancelled):
        engine.probe("x.7z.001")

    assert calls == [""]
