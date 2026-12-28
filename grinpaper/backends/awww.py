import time
from collections.abc import Sequence
from typing import ClassVar

from .. import procs, session
from .base import Backend, BackendError, Wallpaper, run

START_TIMEOUT = 5


class Awww(Backend):
    id = "awww"
    session_type = session.WAYLAND
    commands = ("awww", "awww-daemon")
    modes: ClassVar = {"stretch": "stretch", "zoom": "crop", "center": "no", "max": "fit"}
    extensions = ("png", "jpg", "jpeg", "gif", "webp", "bmp", "tif", "tiff", "tga", "svg")

    def build_commands(self, wallpapers: Sequence[Wallpaper]) -> list[list[str]]:
        return [
            ["awww", "img", "-o", w.monitor, "--resize", self.modes[w.mode], w.image_path]
            for w in wallpapers
        ]

    def _daemon_running(self) -> bool:
        try:
            run(["awww", "query"], timeout=5)
        except BackendError:
            return False
        return True

    def _ensure_daemon(self) -> None:
        if self._daemon_running():
            return
        try:
            helper = procs.Helper(["awww-daemon"])
        except OSError as e:
            raise BackendError(f"awww-daemon: {e.strerror}") from None
        procs.remember("awww-daemon", helper.pid)
        deadline = time.monotonic() + START_TIMEOUT
        while time.monotonic() < deadline:
            if helper.exited():
                raise BackendError(helper.stderr() or "awww-daemon exited unexpectedly")
            if self._daemon_running():
                return
            time.sleep(0.1)
        procs.terminate(helper.pid, "awww-daemon")
        raise BackendError("awww-daemon did not start in time")

    def apply(self, wallpapers: Sequence[Wallpaper]) -> None:
        if not wallpapers:
            return
        self._ensure_daemon()
        for command in self.build_commands(wallpapers):
            run(command)

    def stop(self) -> str | None:
        pid = procs.recorded_pid("awww-daemon")
        if pid:
            procs.terminate(pid, "awww-daemon")
        elif self.unavailable_reason() is None and self._daemon_running():
            return (
                "awww-daemon was not started by grinpaper, so it is still running "
                "and may cover the wallpaper."
            )
        return None
