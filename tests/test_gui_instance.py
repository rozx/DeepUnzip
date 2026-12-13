"""Single-instance path forwarding via QLocalServer / QLocalSocket.

Skipped without PySide6. Uses the temporary `program_dir` fixture so every
test gets its own isolated local socket name and never collides with a real
window or another test.
"""

import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtNetwork import QLocalServer  # noqa: E402

from deepunzip.gui import instance  # noqa: E402
from qt_support import application, process_events, process_until  # noqa: E402


def test_server_name_is_short_and_scoped_to_program_folder(tmp_path):
    a = instance.server_name(tmp_path / "user-a")
    b = instance.server_name(tmp_path / "user-b")

    assert a != b
    assert a.startswith("deepunzip-gui-")
    assert len(a) < 40
    assert a == instance.server_name(tmp_path / "user-a")


def test_message_round_trip_resolves_paths_and_rejects_invalid_payloads(tmp_path):
    encoded = instance.encode_message([str(tmp_path / "a.zip"), "relative.7z"])
    decoded = instance.decode_message(encoded)

    assert decoded == [str(tmp_path / "a.zip"), os.path.abspath("relative.7z")]
    assert instance.decode_message(b"not json\n") is None
    assert instance.decode_message(b'{"paths": "not-a-list"}\n') is None
    assert instance.decode_message(b'{"paths": [123]}\n') is None
    assert instance.decode_message(b"x" * (instance.MAX_MESSAGE_BYTES + 1)) is None


def _spawn_child(code: str, *args: str):
    import subprocess
    import sys

    return subprocess.Popen(
        [sys.executable, "-c", code, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_secondary_instance_forwards_paths_to_primary(program_dir, tmp_path):
    application()
    name = instance.server_name(program_dir)
    received: list[list[str]] = []
    primary = instance.SingleInstance.acquire(name, [], received.append)
    assert primary is not None
    target = str(tmp_path / "archive.zip")
    child_code = (
        "import sys; "
        "from PySide6.QtCore import QCoreApplication; "
        "from deepunzip.gui import instance; "
        "app = QCoreApplication([]); "
        "sec = instance.SingleInstance.acquire("
        "sys.argv[1], [sys.argv[2]], lambda _p: None); "
        "sys.exit(0 if sec is None else 1)"
    )
    proc = _spawn_child(child_code, name, target)
    try:
        process_until(lambda: len(received) == 1 and proc.poll() is not None)
        stdout, stderr = proc.communicate(timeout=5)
        assert proc.returncode == 0, f"stdout={stdout!r} stderr={stderr!r}"
        assert received == [[os.path.abspath(target)]]
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        primary.close()
        process_events()


def test_secondary_instance_with_no_paths_still_wakes_primary(program_dir):
    application()
    name = instance.server_name(program_dir)
    received: list[list[str]] = []
    primary = instance.SingleInstance.acquire(name, [], received.append)
    assert primary is not None
    child_code = (
        "import sys; "
        "from PySide6.QtCore import QCoreApplication; "
        "from deepunzip.gui import instance; "
        "app = QCoreApplication([]); "
        "sec = instance.SingleInstance.acquire(sys.argv[1], [], lambda _p: None); "
        "sys.exit(0 if sec is None else 1)"
    )
    proc = _spawn_child(child_code, name)
    try:
        process_until(lambda: len(received) == 1 and proc.poll() is not None)
        stdout, stderr = proc.communicate(timeout=5)
        assert proc.returncode == 0, f"stdout={stdout!r} stderr={stderr!r}"
        assert received == [[]]
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        primary.close()
        process_events()


def test_stale_socket_from_crashed_process_is_recovered(program_dir, tmp_path):
    application()
    name = instance.server_name(program_dir)
    # Create a real server, find its full socket path, then simulate a crash
    # by leaving a stale socket file behind (on POSIX).
    QLocalServer.removeServer(name)
    stale = QLocalServer()
    assert stale.listen(name)
    socket_path = Path(str(stale.fullServerName()))
    stale.close()
    if os.name != "nt":
        socket_path.write_bytes(b"")

    received: list[list[str]] = []
    recovered = instance.SingleInstance.acquire(name, [], received.append)
    assert recovered is not None
    target = str(tmp_path / "ok.7z")
    child_code = (
        "import sys; "
        "from PySide6.QtCore import QCoreApplication; "
        "from deepunzip.gui import instance; "
        "app = QCoreApplication([]); "
        "ok = instance.try_forward(sys.argv[1], [sys.argv[2]]); "
        "sys.exit(0 if ok else 1)"
    )
    proc = _spawn_child(child_code, name, target)
    try:
        process_until(lambda: len(received) == 1 and proc.poll() is not None)
        stdout, stderr = proc.communicate(timeout=5)
        assert proc.returncode == 0, f"stdout={stdout!r} stderr={stderr!r}"
        assert received == [[target]]
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        recovered.close()
        process_events()


def test_try_forward_drains_all_bytes_across_multiple_writes_without_aborting(
    monkeypatch,
):
    real_cls = instance.QLocalSocket

    class _ChunkedSocket:
        def __init__(self) -> None:
            self.pending = 0
            self.write_waits = 0
            self.disconnected = False
            self.aborted = False
            self.deleted = False
            self._ack = bytearray(b"OK\n")

        def connectToServer(self, _name: str) -> None:
            pass

        def waitForConnected(self, _timeout: int) -> bool:
            return True

        def write(self, data: bytes) -> int:
            self.pending = len(data)
            return len(data)

        def bytesToWrite(self) -> int:
            return self.pending

        def waitForBytesWritten(self, _timeout: int) -> bool:
            self.write_waits += 1
            self.pending = max(0, self.pending - 8)
            return True

        def bytesAvailable(self) -> int:
            return len(self._ack)

        def waitForReadyRead(self, _timeout: int) -> bool:
            return bool(self._ack)

        def readAll(self):
            data = bytes(self._ack)
            self._ack.clear()
            return type("_Buf", (), {"data": lambda _self: data})()

        def disconnectFromServer(self) -> None:
            self.disconnected = True

        def state(self):
            return real_cls.LocalSocketState.UnconnectedState

        def waitForDisconnected(self, _timeout: int) -> bool:
            return True

        def close(self) -> None:
            pass

        def abort(self) -> None:
            self.aborted = True

        def deleteLater(self) -> None:
            self.deleted = True

    fake = _ChunkedSocket()
    fake_cls = type(
        "_SocketFactory",
        (),
        {
            "LocalSocketState": real_cls.LocalSocketState,
            "__new__": staticmethod(lambda _cls: fake),
        },
    )
    monkeypatch.setattr(instance, "QLocalSocket", fake_cls)

    assert instance.try_forward("srv", ["/tmp/a.zip", "/tmp/b.zip"]) is True
    assert fake.pending == 0
    assert fake.write_waits > 1
    assert fake.disconnected is True
    assert fake.aborted is False
    assert fake.deleted is True


def test_try_forward_returns_false_and_aborts_when_write_draining_times_out(
    monkeypatch,
):
    real_cls = instance.QLocalSocket

    class _StalledSocket:
        def __init__(self) -> None:
            self.pending = 0
            self.aborted = False
            self.deleted = False

        def connectToServer(self, _name: str) -> None:
            pass

        def waitForConnected(self, _timeout: int) -> bool:
            return True

        def write(self, data: bytes) -> int:
            self.pending = len(data)
            return len(data)

        def bytesToWrite(self) -> int:
            return self.pending

        def waitForBytesWritten(self, _timeout: int) -> bool:
            return False

        def bytesAvailable(self) -> int:
            return 0

        def waitForReadyRead(self, _timeout: int) -> bool:
            return False

        def readAll(self):
            return type("_Buf", (), {"data": lambda _self: b""})()

        def disconnectFromServer(self) -> None:
            pass

        def state(self):
            return real_cls.LocalSocketState.ConnectedState

        def waitForDisconnected(self, _timeout: int) -> bool:
            return False

        def close(self) -> None:
            pass

        def abort(self) -> None:
            self.aborted = True

        def deleteLater(self) -> None:
            self.deleted = True

    fake = _StalledSocket()
    fake_cls = type(
        "_StalledFactory",
        (),
        {
            "LocalSocketState": real_cls.LocalSocketState,
            "__new__": staticmethod(lambda _cls: fake),
        },
    )
    monkeypatch.setattr(instance, "QLocalSocket", fake_cls)

    assert instance.try_forward("srv", ["/tmp/a.zip"], write_timeout_ms=50) is False
    assert fake.aborted is True
    assert fake.deleted is True


def test_try_forward_returns_false_when_peer_closes_without_ack(monkeypatch):
    real_cls = instance.QLocalSocket

    class _NoAckSocket:
        def __init__(self) -> None:
            self.pending = 0
            self.aborted = False
            self.deleted = False

        def connectToServer(self, _name: str) -> None:
            pass

        def waitForConnected(self, _timeout: int) -> bool:
            return True

        def write(self, data: bytes) -> int:
            self.pending = len(data)
            return len(data)

        def bytesToWrite(self) -> int:
            return self.pending

        def waitForBytesWritten(self, _timeout: int) -> bool:
            self.pending = 0
            return True

        def bytesAvailable(self) -> int:
            return 0

        def waitForReadyRead(self, _timeout: int) -> bool:
            return False

        def readAll(self):
            return type("_Buf", (), {"data": lambda _self: b""})()

        def disconnectFromServer(self) -> None:
            pass

        def state(self):
            return real_cls.LocalSocketState.UnconnectedState

        def waitForDisconnected(self, _timeout: int) -> bool:
            return True

        def close(self) -> None:
            pass

        def abort(self) -> None:
            self.aborted = True

        def deleteLater(self) -> None:
            self.deleted = True

    fake = _NoAckSocket()
    fake_cls = type(
        "_NoAckFactory",
        (),
        {
            "LocalSocketState": real_cls.LocalSocketState,
            "__new__": staticmethod(lambda _cls: fake),
        },
    )
    monkeypatch.setattr(instance, "QLocalSocket", fake_cls)

    assert instance.try_forward("srv", ["/tmp/a.zip"], write_timeout_ms=100) is False
    assert fake.aborted is True
    assert fake.deleted is True


def test_secondary_keeps_paths_when_primary_exits_without_acknowledging(
    program_dir, tmp_path
):
    """If the primary rejects a handoff while closing (returns False from
    `on_paths` and closes its server), the secondary does not drop the opened
    paths: it acquires ownership and runs them itself."""
    application()
    name = instance.server_name(program_dir)
    rejected: list[list[str]] = []

    def rejecting_handler(paths: list[str]) -> bool:
        rejected.append(paths)
        primary.close()
        return False

    primary = instance.SingleInstance.acquire(name, [], rejecting_handler)
    assert primary is not None
    target = str(tmp_path / "late.zip")
    child_code = (
        "import sys; "
        "from PySide6.QtCore import QCoreApplication; "
        "from deepunzip.gui import instance; "
        "app = QCoreApplication([]); "
        "inst = instance.SingleInstance.acquire("
        "sys.argv[1], [sys.argv[2]], lambda _p: None); "
        "ok = inst is not None; "
        "inst and inst.close(); "
        "sys.exit(0 if ok else 1)"
    )
    proc = _spawn_child(child_code, name, target)
    try:
        process_until(lambda: proc.poll() is not None)
        stdout, stderr = proc.communicate(timeout=5)
        assert proc.returncode == 0, f"stdout={stdout!r} stderr={stderr!r}"
        assert rejected == [[target]]
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        primary.close()
        process_events()


def test_acquire_does_not_remove_live_server_when_forward_fails(
    program_dir, monkeypatch
):
    application()
    name = instance.server_name(program_dir)
    primary = instance.SingleInstance.acquire(name, [], lambda _p: None)
    assert primary is not None
    removed = []
    monkeypatch.setattr(QLocalServer, "removeServer", removed.append)
    # A payload exceeding MAX_MESSAGE_BYTES cannot be forwarded, yet must not
    # tear down the live primary server socket.
    oversized = ["/" + "a" * 2048 for _ in range(600)]
    try:
        fallback = instance.SingleInstance.acquire(name, oversized, lambda _p: None)
        assert fallback is not None
        assert removed == []
        fallback.close()
    finally:
        primary.close()
        process_events()


def test_try_forward_delivers_large_payload_end_to_end(program_dir, tmp_path):
    """Forward a >300 KB batch (larger than typical OS socket buffers) from a
    real secondary process so `try_forward` must drain across multiple writes."""
    import json

    application()
    name = instance.server_name(program_dir)
    received: list[list[str]] = []
    large_paths = [
        str(tmp_path / ("x" * 60) / f"folder_{i:04d}" / f"archive_{i:04d}.7z")
        for i in range(3000)
    ]
    assert len(instance.encode_message(large_paths)) > 300_000

    paths_file = tmp_path / "paths.json"
    paths_file.write_text(json.dumps(large_paths), encoding="utf-8")
    primary = instance.SingleInstance.acquire(name, [], received.append)
    assert primary is not None
    child_code = (
        "import json, sys; "
        "from PySide6.QtCore import QCoreApplication; "
        "from deepunzip.gui import instance; "
        "app = QCoreApplication([]); "
        "paths = json.loads(open(sys.argv[2], encoding='utf-8').read()); "
        "ok = instance.try_forward(sys.argv[1], paths, write_timeout_ms=5000); "
        "sys.exit(0 if ok else 1)"
    )
    proc = _spawn_child(child_code, name, str(paths_file))
    try:
        process_until(lambda: len(received) == 1 and proc.poll() is not None)
        stdout, stderr = proc.communicate(timeout=5)
        assert proc.returncode == 0, f"stdout={stdout!r} stderr={stderr!r}"
        assert received == [large_paths]
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        primary.close()
        process_events()
