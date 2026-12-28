from .. import session
from .base import Backend, run


class Xwallpaper(Backend):
    id = "xwallpaper"
    session = session.X11
    commands = ("xwallpaper",)
    modes = {"stretch": "--stretch", "zoom": "--zoom", "center": "--center",
             "tile": "--tile", "max": "--maximize"}
    extensions = ("png", "jpg", "jpeg", "xpm")

    def build_command(self, wallpapers):
        command = ["xwallpaper"]
        for w in wallpapers:
            command += ["--output", w.monitor, self.modes[w.mode], w.image_path]
        return command

    def apply(self, wallpapers):
        if wallpapers:
            run(self.build_command(wallpapers))
