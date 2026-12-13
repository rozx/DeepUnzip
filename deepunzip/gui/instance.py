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
from pathlib import Path
from typing import Callable, Optional, Sequence

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QAbstractSocket, QLocalServer, QLocalSocket

# Generous limit for one batch of forwarded paths (UTF-8 JSON line).
MAX_MESSAGE_BYTES = 1024 * 1024
_CONNECT_TIMEOUT_MS = 500
_WRITE_TIMEOUT_MS = 1000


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


def try_forward(
    name: str, paths: Sequence[str], timeout_ms: int = _CONNECT_TIMEOUT_MS
) -> bool:
    """Send `paths` to an already-listening server at `name`.

    Returns True only if a live server accepted the connection and the
    message bytes were written.
    """
    socket = QLocalSocket()
    try:
        socket.connectToServer(name)
        if not socket.waitForConnected(timeout_ms):
            return False
        payload = encode_message(paths)
        written = int(socket.write(payload))
        if written != len(payload):
            return False
        socket.flush()
        socket.waitForBytesWritten(_WRITE_TIMEOUT_MS)
        socket.disconnectFromServer()
        return True
    finally:
        socket.abort()
        socket.deleteLater()


class SingleInstance:
    """Holds the `QLocalServer` for the primary window and delivers forwarded
    paths to `on_paths` on the Qt interface thread."""

    def __init__(
        self,
        server: Optional[QLocalServer],
        on_paths: Callable[[list[str]], None],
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
        on_paths: Callable[[list[str]], None],
        parent: Optional[QObject] = None,
    ) -> Optional["SingleInstance"]:
        """Either forward `paths` to an existing instance (returning None) or
        become the primary instance (returning a live `SingleInstance`).

        Uses a race-free sequence: try connect -> try listen -> on address in
        use, retry connect before removing a stale POSIX socket.
        """
        if try_forward(name, paths):
            return None

        server = QLocalServer(parent)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if server.listen(name):
            return cls(server, on_paths)

        if server.serverError() == QAbstractSocket.SocketError.AddressInUseError:
            # Another process may have started listening milliseconds ago.
            if try_forward(name, paths):
                server.deleteLater()
                return None
            # Stale socket left by a crashed process: remove and retry once.
            QLocalServer.removeServer(name)
            if server.listen(name):
                return cls(server, on_paths)
            if try_forward(name, paths):
                server.deleteLater()
                return None

        # Fail open: even if local sockets are unavailable in a sandbox,
        # still let the graphical program open normally.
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
        self._drop(client)
        paths = decode_message(raw)
        if paths is not None:
            self._on_paths(paths)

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
