from collections.abc import Sequence
from typing import ClassVar

from .. import session
from .base import Backend, Wallpaper, run


class Xwallpaper(Backend):
    id = "xwallpaper"
    session_type = session.X11
    commands = ("xwallpaper",)
    modes: ClassVar = {
        "stretch": "--stretch",
        "zoom": "--zoom",
        "center": "--center",
        "tile": "--tile",
        "max": "--maximize",
    }
    extensions = ("png", "jpg", "jpeg", "xpm")

    def build_command(self, wallpapers: Sequence[Wallpaper]) -> list[str]:
        command = ["xwallpaper"]
        for w in wallpapers:
            command += ["--output", w.monitor, self.modes[w.mode], w.image_path]
        return command

    def apply(self, wallpapers: Sequence[Wallpaper]) -> None:
        if wallpapers:
            run(self.build_command(wallpapers))
