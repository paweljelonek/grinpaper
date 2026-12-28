"""Lists active monitors under the names wallpaper programs expect."""

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple

from . import session

DRM_DIR = Path("/sys/class/drm")


class Monitor(NamedTuple):
    name: str
    resolution: str


def _output(*command: str) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True, timeout=5).stdout


def parse_xrandr(text: str) -> list[Monitor]:
    found = re.findall(r"^(\S+) connected (?:primary )?(\d+x\d+)\+", text, re.M)
    return [Monitor(*item) for item in found]


def parse_sway(text: str) -> list[Monitor]:
    result = []
    for output in json.loads(text):
        if output.get("active"):
            mode = output.get("current_mode") or {}
            result.append(Monitor(output["name"], f"{mode.get('width')}x{mode.get('height')}"))
    return result


def parse_hyprland(text: str) -> list[Monitor]:
    return [
        Monitor(m["name"], f"{m['width']}x{m['height']}")
        for m in json.loads(text)
        if not m.get("disabled")
    ]


def parse_wlr_randr(text: str) -> list[Monitor]:
    result = []
    for block in re.split(r"^(?=\S)", text, flags=re.M):
        mode = re.search(r"^\s+(\d+x\d+) px.*\bcurrent\b", block, re.M)
        if mode and re.search(r"^\s+Enabled: yes", block, re.M):
            result.append(Monitor(block.split()[0], mode.group(1)))
    return result


def read_sysfs(drm_dir: Path = DRM_DIR) -> list[Monitor]:
    result = []
    for path in sorted(drm_dir.glob("card*-*")):
        try:
            if (path / "enabled").read_text().strip() != "enabled":
                continue
            modes = (path / "modes").read_text().split()
        except OSError:
            continue
        result.append(Monitor(path.name.split("-", 1)[1], modes[0] if modes else ""))
    return result


def _wayland_sources() -> Iterator[Callable[[], list[Monitor]]]:
    if os.environ.get("SWAYSOCK") and shutil.which("swaymsg"):
        yield lambda: parse_sway(_output("swaymsg", "-r", "-t", "get_outputs"))
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
        yield lambda: parse_hyprland(_output("hyprctl", "monitors", "-j"))
    if shutil.which("wlr-randr"):
        yield lambda: parse_wlr_randr(_output("wlr-randr"))
    yield read_sysfs


def get_monitors() -> list[Monitor]:
    if session.current() == session.X11:
        return parse_xrandr(_output("xrandr", "--query"))
    for source in _wayland_sources():
        try:
            found = source()
        except (OSError, subprocess.SubprocessError, ValueError, KeyError):
            continue
        if found:
            return found
    return []
