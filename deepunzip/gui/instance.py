"""
Single-instance path forwarding for the graphical program.
图形界面程序的单实例路径转发。

When another window for the same user data folder is already running, a new
launch forwards its opened paths (resolved to absolute paths) over a local
socket / named pipe and exits immediately, preventing same-folder conflicts
when opening multiple archives at once.
"""

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Callable, Optional, Sequence

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QAbstractSocket, QLocalServer, QLocalSocket

# Generous limit for one batch of forwarded paths (UTF-8 JSON line).
MAX_MESSAGE_BYTES = 1024 * 1024
_CONNECT_TIMEOUT_MS = 500
_WRITE_TIMEOUT_MS = 3000

_ACK = b"OK\n"
_MAX_ACK_BYTES = 64
_SHUTDOWN_RETRY_DELAY = 0.05
_SHUTDOWN_RETRY_ATTEMPTS = 6

_FORWARD_SENT = "sent"
_FORWARD_NO_SERVER = "no_server"
_FORWARD_CLOSED = "closed"
_FORWARD_FAILED = "failed"


def server_name(folder: Path) -> str:
    """A short local server name scoped to `folder` (the user's data folder).

    Short enough to fit well under POSIX's 108-byte `sun_path` limit while
    isolating different OS users and pytest's temporary `program_dir`.
    """
    normalized = os.path.normcase(str(folder.resolve()))
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    return f"deepunzip-gui-{digest}"


def encode_message(paths: Sequence[str]) -> bytes:
    """Serialize `paths` (as absolute paths) into one UTF-8 JSON line."""
    absolute = [os.path.abspath(path) for path in paths]
    return (json.dumps({"paths": absolute}, ensure_ascii=False) + "\n").encode("utf-8")


def decode_message(raw: bytes) -> Optional[list[str]]:
    """Parse one UTF-8 JSON line produced by `encode_message`, or None."""
    if not raw or len(raw) > MAX_MESSAGE_BYTES:
        return None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    paths = payload.get("paths")
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        return None
    return list(paths)


def _forward(
    name: str,
    paths: Sequence[str],
    timeout_ms: int = _CONNECT_TIMEOUT_MS,
    write_timeout_ms: int = _WRITE_TIMEOUT_MS,
) -> str:
    """Attempt to deliver `paths` to `name` and confirm receiver acceptance.

    Distinguishes missing servers (`no_server`), peers that closed or rejected
    without acknowledging (`closed`), and timeouts/oversized payloads (`failed`).
    """
    payload = encode_message(paths)
    if len(payload) > MAX_MESSAGE_BYTES:
        return _FORWARD_FAILED
    socket = QLocalSocket()
    sent = False
    try:
        socket.connectToServer(name)
        if not socket.waitForConnected(timeout_ms):
            return _FORWARD_NO_SERVER
        written = int(socket.write(payload))
        if written != len(payload):
            return _FORWARD_FAILED
        deadline = time.monotonic() + max(write_timeout_ms, 1) / 1000.0
        while int(socket.bytesToWrite()) > 0:
            remaining_ms = int((deadline - time.monotonic()) * 1000)
            if remaining_ms <= 0:
                return _FORWARD_FAILED
            if not socket.waitForBytesWritten(remaining_ms):
                if int(socket.bytesToWrite()) > 0:
                    if socket.state() == QLocalSocket.LocalSocketState.UnconnectedState:
                        return _FORWARD_CLOSED
                    return _FORWARD_FAILED
        # Wait for the primary to accept the paths and reply `OK\n`, so a
        # primary that is already shutting down cannot silently drop the batch.
        ack = bytearray()
        while b"\n" not in ack:
            if int(socket.bytesAvailable()) > 0:
                ack.extend(bytes(socket.readAll().data()))
                if len(ack) > _MAX_ACK_BYTES:
                    return _FORWARD_FAILED
                continue
            if socket.state() == QLocalSocket.LocalSocketState.UnconnectedState:
                return _FORWARD_CLOSED
            remaining_ms = int((deadline - time.monotonic()) * 1000)
            if remaining_ms <= 0:
                return _FORWARD_FAILED
            if not socket.waitForReadyRead(remaining_ms):
                if int(socket.bytesAvailable()) > 0:
                    ack.extend(bytes(socket.readAll().data()))
                    continue
                if socket.state() == QLocalSocket.LocalSocketState.UnconnectedState:
                    return _FORWARD_CLOSED
                return _FORWARD_FAILED
        if bytes(ack.split(b"\n", 1)[0]) != b"OK":
            return _FORWARD_CLOSED
        # Graceful disconnect preserves flushed bytes for the peer; never
        # call abort() once the receiver has acknowledged.
        socket.disconnectFromServer()
        if socket.state() != QLocalSocket.LocalSocketState.UnconnectedState:
            remaining_ms = max(int((deadline - time.monotonic()) * 1000), 1)
            socket.waitForDisconnected(remaining_ms)
        sent = True
        return _FORWARD_SENT
    finally:
        if not sent:
            socket.abort()
        elif socket.state() != QLocalSocket.LocalSocketState.UnconnectedState:
            socket.close()
        socket.deleteLater()


def try_forward(
    name: str,
    paths: Sequence[str],
    timeout_ms: int = _CONNECT_TIMEOUT_MS,
    write_timeout_ms: int = _WRITE_TIMEOUT_MS,
) -> bool:
    """Send `paths` to an already-listening server at `name`.

    Returns True only if a live server accepted the connection, every byte
    drained, and the receiver acknowledged handing off the paths.
    """
    return (
        _forward(name, paths, timeout_ms=timeout_ms, write_timeout_ms=write_timeout_ms)
        == _FORWARD_SENT
    )


class SingleInstance:
    """Holds the `QLocalServer` for the primary window and delivers forwarded
    paths to `on_paths` on the Qt interface thread."""

    def __init__(
        self,
        server: Optional[QLocalServer],
        on_paths: Callable[[list[str]], object],
    ) -> None:
        self._server = server
        self._on_paths = on_paths
        self._buffers: dict[QLocalSocket, bytearray] = {}
        if self._server is not None:
            self._server.newConnection.connect(self._accept_all)

    @classmethod
    def acquire(
        cls,
        name: str,
        paths: Sequence[str],
        on_paths: Callable[[list[str]], object],
        parent: Optional[QObject] = None,
    ) -> Optional["SingleInstance"]:
        """Either forward `paths` to an existing instance (returning None) or
        become the primary instance (returning a live `SingleInstance`).

        Uses a race-free sequence: try connect -> try listen -> on address in
        use, retry connect before removing a stale POSIX socket. If a closing
        primary disconnects without acknowledging, wait briefly to take over
        listening (or fail open) so opened paths are never dropped.
        """
        first = _forward(name, paths)
        if first == _FORWARD_SENT:
            return None
        if first == _FORWARD_FAILED:
            # A live server exists (or the payload exceeded the limit): fail
            # open without removing the live server's socket.
            return cls(None, on_paths)

        server = QLocalServer(parent)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if server.listen(name):
            return cls(server, on_paths)

        if server.serverError() == QAbstractSocket.SocketError.AddressInUseError:
            for attempt in range(_SHUTDOWN_RETRY_ATTEMPTS):
                if attempt > 0:
                    time.sleep(_SHUTDOWN_RETRY_DELAY)
                    if server.listen(name):
                        return cls(server, on_paths)
                retry = _forward(name, paths)
                if retry == _FORWARD_SENT:
                    server.deleteLater()
                    return None
                if retry == _FORWARD_FAILED:
                    server.deleteLater()
                    return cls(None, on_paths)
                if retry == _FORWARD_NO_SERVER:
                    # Stale socket left by a crashed process: remove and retry.
                    QLocalServer.removeServer(name)
                    if server.listen(name):
                        return cls(server, on_paths)
                    if _forward(name, paths) == _FORWARD_SENT:
                        server.deleteLater()
                        return None
                    break
                # retry == _FORWARD_CLOSED: previous primary is still exiting;
                # loop and try to listen once it closes its socket.

        # Fail open: even if local sockets are unavailable in a sandbox or the
        # old primary hasn't released the name yet, open this window normally.
        server.deleteLater()
        return cls(None, on_paths)

    def _accept_all(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            client = self._server.nextPendingConnection()
            if client is None:
                continue
            self._buffers[client] = bytearray()
            client.readyRead.connect(lambda c=client: self._read(c))
            client.disconnected.connect(lambda c=client: self._finish(c))
            if int(client.bytesAvailable()) > 0:
                self._read(client)

    def _read(self, client: QLocalSocket) -> None:
        buf = self._buffers.get(client)
        if buf is None:
            return
        chunk = bytes(client.readAll().data())
        if not chunk:
            return
        if len(buf) + len(chunk) > MAX_MESSAGE_BYTES:
            self._drop(client)
            return
        buf.extend(chunk)
        if b"\n" in buf:
            line, _rest = buf.split(b"\n", 1)
            self._deliver(client, bytes(line))

    def _finish(self, client: QLocalSocket) -> None:
        buf = self._buffers.get(client)
        if buf:
            self._deliver(client, bytes(buf))
        else:
            self._drop(client)

    def _deliver(self, client: QLocalSocket, raw: bytes) -> None:
        self._buffers.pop(client, None)
        paths = decode_message(raw)
        accepted = False
        if paths is not None:
            accepted = self._on_paths(paths) is not False
        if accepted:
            client.write(_ACK)
            client.flush()
            client.disconnectFromServer()
            if client.state() == QLocalSocket.LocalSocketState.UnconnectedState:
                client.deleteLater()
            else:
                client.disconnected.connect(client.deleteLater)
        else:
            client.close()
            client.deleteLater()

    def _drop(self, client: QLocalSocket) -> None:
        self._buffers.pop(client, None)
        client.close()
        client.deleteLater()

    def close(self) -> None:
        for client in list(self._buffers):
            self._drop(client)
        server, self._server = self._server, None
        if server is not None:
            server.close()
            server.deleteLater()
