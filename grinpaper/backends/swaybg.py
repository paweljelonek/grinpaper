import re
import time
from collections.abc import Sequence
from typing import ClassVar

from .. import procs, session
from .base import Backend, BackendError, Wallpaper

SETTLE_TIME = 0.7  # seconds to let swaybg draw, or fail, before replacing the old one


def _readable(log: str) -> str:
    """Drop log prefixes and repeated lines: "… [main.c:621] Failed" -> "Failed"."""
    lines = [re.sub(r"^.*?\[\S+:\d+\] ", "", line) for line in log.splitlines()]
    return "\n".join(dict.fromkeys(line for line in lines if "config" not in line))


class Swaybg(Backend):
    id = "swaybg"
    session_type = session.WAYLAND
    commands = ("swaybg",)
    modes: ClassVar = {
        "stretch": "stretch",
        "zoom": "fill",
        "center": "center",
        "tile": "tile",
        "max": "fit",
    }
    extensions = ("png", "jpg", "jpeg", "bmp", "gif")

    def build_command(self, wallpapers: Sequence[Wallpaper]) -> list[str]:
        command = ["swaybg"]
        for w in wallpapers:
            command += ["-o", w.monitor, "-i", w.image_path, "-m", self.modes[w.mode]]
        return command

    def apply(self, wallpapers: Sequence[Wallpaper]) -> None:
        if not wallpapers:
            self.stop()
            return
        old_pid = procs.recorded_pid("swaybg")
        try:
            helper = procs.Helper(self.build_command(wallpapers))
        except OSError as e:
            raise BackendError(f"swaybg: {e.strerror}") from None
        deadline = time.monotonic() + SETTLE_TIME
        while time.monotonic() < deadline and not helper.exited():
            time.sleep(0.05)
        # swaybg keeps running when an image cannot be loaded, it only logs it
        errors = helper.stderr()
        if helper.exited() or "Failed to load" in errors:
            procs.terminate(helper.pid, "swaybg")
            raise BackendError(_readable(errors) or "swaybg exited unexpectedly")
        procs.remember("swaybg", helper.pid)
        if old_pid:
            procs.terminate(old_pid, "swaybg")

    def stop(self) -> str | None:
        pid = procs.recorded_pid("swaybg")
        if pid:
            procs.terminate(pid, "swaybg")
        return None
