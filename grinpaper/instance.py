"""Single instance: a second launch asks the first one to show its window."""

import socket
from collections.abc import Callable
from pathlib import Path

from gi.repository import GLib

from . import paths


def _socket_path() -> Path:
    return paths.runtime_dir() / "app.sock"


def notify_running(message: bytes) -> bool:
    """Send message to a running instance. Return False if there is none."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(2)
        try:
            client.connect(str(_socket_path()))
            client.sendall(message)
        except OSError:
            return False
    return True


def listen(on_show: Callable[[], None]) -> socket.socket:
    """Become the primary instance. Keep the returned socket referenced."""
    path = _socket_path()
    path.unlink(missing_ok=True)  # left over from a crash, nobody answered on it
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(4)

    def on_connection(_fd: int, _condition: GLib.IOCondition) -> bool:
        connection, _ = server.accept()
        with connection:
            connection.settimeout(1)
            try:
                if connection.recv(16) == b"show":
                    on_show()
            except OSError:
                pass
        return True

    GLib.unix_fd_add_full(
        GLib.PRIORITY_DEFAULT, server.fileno(), GLib.IOCondition.IN, on_connection
    )
    return server
