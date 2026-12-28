import shutil
import subprocess
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from typing import ClassVar, NamedTuple

from .. import session

MODES = ("stretch", "zoom", "center", "tile", "max")
FALLBACK_MODE = "zoom"


class BackendError(Exception):
    """A wallpaper could not be set; the message is shown to the user."""


class Wallpaper(NamedTuple):
    monitor: str
    image_path: str
    mode: str


class Backend(ABC):
    """A program that draws wallpapers. Subclasses must define all attributes."""

    id: ClassVar[str]  # also the name shown in the GUI
    session_type: ClassVar[str]  # session.X11 or session.WAYLAND
    commands: ClassVar[Sequence[str]]  # executables that must be on PATH
    modes: ClassVar[Mapping[str, str]]  # GUI mode -> value understood by the program
    extensions: ClassVar[Sequence[str]]  # image types offered in the file dialog

    def unavailable_reason(self) -> str | None:
        """Return why the backend cannot be used now, or None if it can."""
        if not all(shutil.which(command) for command in self.commands):
            return "not installed"
        if session.current() != self.session_type:
            return "requires " + {session.X11: "X11", session.WAYLAND: "Wayland"}[self.session_type]
        if self.session_type == session.WAYLAND and not session.has_layer_shell():
            return "compositor lacks wlr-layer-shell"
        return None

    def supported_mode(self, mode: str) -> str:
        return mode if mode in self.modes else FALLBACK_MODE

    def mode_note(self, mode: str, monitor: str) -> str:
        """Explain to the user that an unsupported mode gets replaced."""
        return f"{self.id} does not support “{mode}”, using “{FALLBACK_MODE}” on {monitor}."

    @abstractmethod
    def apply(self, wallpapers: Sequence[Wallpaper]) -> None:
        """Set the wallpapers or raise BackendError."""

    def stop(self) -> str | None:
        """Stop what grinpaper started. Return a note for the user, if any."""
        return None


def run(command: list[str], timeout: float = 30) -> None:
    """Run a short-lived command, turning any failure into BackendError."""
    try:
        result = subprocess.run(
            command,
            check=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise BackendError(f"{command[0]} did not respond") from None
    except OSError as e:
        raise BackendError(f"{command[0]}: {e.strerror}") from None
    if result.returncode != 0:
        raise BackendError(result.stderr.strip() or f"{command[0]} failed ({result.returncode})")
