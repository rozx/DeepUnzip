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


def test_secondary_instance_forwards_paths_to_primary(program_dir, tmp_path):
    application()
    name = instance.server_name(program_dir)
    received: list[list[str]] = []
    primary = instance.SingleInstance.acquire(name, [], received.append)
    assert primary is not None
    try:
        target = str(tmp_path / "archive.zip")
        secondary = instance.SingleInstance.acquire(
            name, [target], lambda _paths: pytest.fail("secondary must not listen")
        )
        assert secondary is None
        process_until(lambda: len(received) == 1)
        assert received == [[os.path.abspath(target)]]
    finally:
        primary.close()
        process_events()


def test_secondary_instance_with_no_paths_still_wakes_primary(program_dir):
    application()
    name = instance.server_name(program_dir)
    received: list[list[str]] = []
    primary = instance.SingleInstance.acquire(name, [], received.append)
    assert primary is not None
    try:
        secondary = instance.SingleInstance.acquire(name, [], lambda _p: None)
        assert secondary is None
        process_until(lambda: len(received) == 1)
        assert received == [[]]
    finally:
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
    try:
        assert instance.try_forward(name, [str(tmp_path / "ok.7z")]) is True
        process_until(lambda: len(received) == 1)
        assert received == [[str(tmp_path / "ok.7z")]]
    finally:
        recovered.close()
        process_events()
