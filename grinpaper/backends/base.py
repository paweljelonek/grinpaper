import shutil
import subprocess
from typing import NamedTuple

from .. import session

MODES = ("stretch", "zoom", "center", "tile", "max")
FALLBACK_MODE = "zoom"


class BackendError(Exception):
    """A wallpaper could not be set; the message is shown to the user."""


class Wallpaper(NamedTuple):
    monitor: str
    image_path: str
    mode: str


class Backend:
    id = ""             # also the name shown in the GUI
    session = ""        # session.X11 or session.WAYLAND
    commands = ()       # executables that must be on PATH
    modes = {}          # GUI mode -> value understood by the program
    extensions = ()     # image types offered in the file dialog

    def unavailable_reason(self):
        """Return why the backend cannot be used now, or None if it can."""
        if not all(shutil.which(command) for command in self.commands):
            return "not installed"
        if session.current() != self.session:
            return "requires " + {session.X11: "X11", session.WAYLAND: "Wayland"}[self.session]
        if self.session == session.WAYLAND and not session.has_layer_shell():
            return "compositor lacks wlr-layer-shell"
        return None

    def supported_mode(self, mode):
        return mode if mode in self.modes else FALLBACK_MODE

    def apply(self, wallpapers):
        """Set the wallpapers or raise BackendError."""
        raise NotImplementedError

    def stop(self):
        """Stop what grinpaper started. Return a note for the user, if any."""
        return None


def run(command, timeout=30):
    """Run a short-lived command, turning any failure into BackendError."""
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise BackendError(f"{command[0]} did not respond") from None
    except OSError as e:
        raise BackendError(f"{command[0]}: {e.strerror}") from None
    if result.returncode != 0:
        raise BackendError(result.stderr.strip() or f"{command[0]} failed ({result.returncode})")
