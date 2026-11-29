"""
Live progress from a 7-Zip extraction.
读取 7-Zip 解压的实时进度。

With `-bsp2`, 7-Zip writes its percentage line to stderr and redraws it in
place: Windows separates updates with `\\r` when stderr is redirected, a
console build erases them with `\\b`. Error lines (`ERROR: …`) go to the same
stream, so the parser keeps every non-progress segment as error text for
`archive_utils._raise_for_7z_error`. stdout keeps 7-Zip's normal output.
"""

import contextlib
import os
import queue
import re
import subprocess
import threading
from typing import IO, Callable, Optional

from deepunzip.modules import seven_zip_runtime
from deepunzip.modules.run_control import ExtractionCancelled, RunControl

_SEPARATORS = re.compile(rb"[\b\r\n]")
_PERCENT = re.compile(rb"^\s*(\d{1,3})%")
# Size-only status lines shown before the total is known, e.g. "  0M Scan …".
_STATUS = re.compile(rb"^\s*\d+[KMGTP]\s")


class ProgressParser:
    """Feed raw stderr bytes; get percentages and the remaining error text."""

    def __init__(self) -> None:
        self._pending = b""
        self._text: list[bytes] = []

    def feed(self, data: bytes) -> list[int]:
        segments = _SEPARATORS.split(self._pending + data)
        self._pending = segments.pop()
        return [p for p in map(self._segment, segments) if p is not None]

    def close(self) -> list[int]:
        rest, self._pending = self._pending, b""
        percent = self._segment(rest)
        return [] if percent is None else [percent]

    @property
    def text(self) -> bytes:
        return b"\n".join(self._text)

    def _segment(self, segment: bytes) -> Optional[int]:
        match = _PERCENT.match(segment)
        if match:
            return min(int(match.group(1)), 100)
        if segment.strip() and not _STATUS.match(segment):
            self._text.append(segment.strip())
        return None


def run_with_progress(
    cmd: list[str], on_progress: Callable[[int], None]
) -> tuple[bytes, bytes, int]:
    """Run 7-Zip, reporting percentages; return stdout, error text and exit code."""
    parser = ProgressParser()
    chunks: list[bytes] = []
    with subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **seven_zip_runtime.child_process_options(),
    ) as process:
        stdout, stderr = process.stdout, process.stderr
        assert stdout is not None and stderr is not None
        # Drain stdout in the background so a full pipe never blocks 7-Zip.
        reader = threading.Thread(target=lambda: chunks.append(stdout.read()))
        reader.daemon = True
        reader.start()
        try:
            while True:
                data = os.read(stderr.fileno(), 4096)  # returns what is available
                if not data:
                    break
                for percent in parser.feed(data):
                    on_progress(percent)
            for percent in parser.close():
                on_progress(percent)
        except BaseException:
            # Left early (Ctrl+C in the console program): 7-Zip must not go
            # on alone. Started without a console window, it has no part in
            # the program's console on Windows and never sees the interrupt.
            _stop(process)
            raise
        reader.join()
        code = process.wait()
    return b"".join(chunks), parser.text, code


# ------------------------------
# Cancellable runner
# ------------------------------

# How often the calling thread looks at the control while 7-Zip is silent.
POLL_SECONDS = 0.1
# How long a terminated 7-Zip gets to end before it is killed.
KILL_AFTER_SECONDS = 5.0
_READER_JOIN_SECONDS = 5.0

_Chunk = tuple[bool, Optional[bytes]]  # (is stderr, data; None at end of stream)


def _pump(stream: IO[bytes], is_stderr: bool, sink: "queue.Queue[_Chunk]") -> None:
    """Move a pipe's bytes to the queue (helper thread; never parses or emits)."""
    try:
        while True:
            data = os.read(stream.fileno(), 65536)  # returns what is available
            if not data:
                break
            sink.put((is_stderr, data))
    except (OSError, ValueError):
        pass  # the pipe was closed under us after a kill
    finally:
        sink.put((is_stderr, None))


def _stop(process: "subprocess.Popen[bytes]") -> None:
    """Terminate the process; kill it if it has not ended in time."""
    with contextlib.suppress(OSError):
        process.terminate()
    try:
        process.wait(timeout=KILL_AFTER_SECONDS)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            process.kill()
        process.wait()


def run_cancellable(
    cmd: list[str],
    control: RunControl,
    on_progress: Optional[Callable[[int], None]] = None,
) -> tuple[bytes, bytes, int]:
    """Run 7-Zip so that `control` can stop it at any moment.

    Returns stdout, stderr and the exit code; with `on_progress`, percentages
    are reported and stderr is the remaining error text, as in
    `run_with_progress`. Both pipes are read on helper threads while this
    thread waits with a short timeout and looks at the control, so a 7-Zip
    that prints nothing (`7z l`, or extraction without `-bsp2`) is stopped as
    promptly as one that reports progress. `on_progress` is called on this
    thread only.

    Raises ExtractionCancelled when a cancel was requested, before or during
    the run. The exit code of a cancelled run is never returned: a terminated
    process reports 1 on Windows, which is also a 7-Zip warning code.
    """
    if control.cancelled:
        raise ExtractionCancelled()
    parser = ProgressParser() if on_progress is not None else None
    stdout_chunks: list[bytes] = []
    stderr_chunks: list[bytes] = []
    chunks: "queue.Queue[_Chunk]" = queue.Queue()
    process = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **seven_zip_runtime.child_process_options(),
    )
    stdout, stderr = process.stdout, process.stderr
    assert stdout is not None and stderr is not None
    readers = [
        threading.Thread(target=_pump, args=(stdout, False, chunks), daemon=True),
        threading.Thread(target=_pump, args=(stderr, True, chunks), daemon=True),
    ]
    for reader in readers:
        reader.start()
    ended = False
    try:
        open_streams = len(readers)
        while open_streams and not control.cancelled:
            try:
                is_stderr, data = chunks.get(timeout=POLL_SECONDS)
            except queue.Empty:
                continue
            if data is None:
                open_streams -= 1
            elif not is_stderr:
                stdout_chunks.append(data)
            elif parser is None or on_progress is None:
                stderr_chunks.append(data)
            else:
                for percent in parser.feed(data):
                    on_progress(percent)
        while not control.cancelled:
            try:
                process.wait(timeout=POLL_SECONDS)
            except subprocess.TimeoutExpired:
                continue
            ended = True
            break
    finally:
        if not ended:
            _stop(process)
        for reader in readers:
            reader.join(timeout=_READER_JOIN_SECONDS)
        stdout.close()
        stderr.close()
    if control.cancelled:
        raise ExtractionCancelled()
    if parser is not None and on_progress is not None:
        for percent in parser.close():
            on_progress(percent)
        return b"".join(stdout_chunks), parser.text, process.returncode
    return b"".join(stdout_chunks), b"".join(stderr_chunks), process.returncode
