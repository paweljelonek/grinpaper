"""Detection of the session type and of the compositor's capabilities."""
import os
import socket
import struct

X11 = "x11"
WAYLAND = "wayland"
LAYER_SHELL = "zwlr_layer_shell_v1"


def current():
    if os.environ.get("WAYLAND_DISPLAY"):
        return WAYLAND
    if os.environ.get("DISPLAY"):
        return X11
    return None


def display_name():
    return os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY") or ""


def _recv_exact(sock, size):
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise OSError("Wayland connection closed")
        data += chunk
    return data


def wayland_globals(timeout=2):
    """Return the names of protocols offered by the compositor.

    A minimal Wayland client: wl_display.get_registry followed by
    wl_display.sync, reading events until the sync is confirmed."""
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), os.environ["WAYLAND_DISPLAY"])
    registry, callback = 2, 3
    names = set()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect(path)
        sock.sendall(struct.pack("=III", 1, 12 << 16 | 1, registry)
                     + struct.pack("=III", 1, 12 << 16 | 0, callback))
        while True:
            obj, size_opcode = struct.unpack("=II", _recv_exact(sock, 8))
            body = _recv_exact(sock, (size_opcode >> 16) - 8)
            if obj == callback:
                return names
            if obj == registry and size_opcode & 0xFFFF == 0:
                length = struct.unpack_from("=I", body, 4)[0]
                names.add(body[8:8 + length - 1].decode())


def has_layer_shell():
    try:
        return LAYER_SHELL in wayland_globals()
    except (OSError, struct.error):
        return False
