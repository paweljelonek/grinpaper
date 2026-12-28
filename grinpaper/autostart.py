import sys
from pathlib import Path

from . import info, paths


def _desktop_file() -> Path:
    return paths.config_home() / "autostart" / "grinpaper.desktop"


def _quote(arg: str) -> str:
    """Quote an Exec argument as the Desktop Entry specification requires."""
    for char in '\\"`$':
        arg = arg.replace(char, "\\" + char)
    return '"' + arg.replace("\\", "\\\\").replace("%", "%%") + '"'


def exec_command() -> str:
    root = info.PACKAGE_DIR.parent
    if str(root) == "/usr/share/grinpaper":  # installed from the .deb package
        return "grinpaper --startup"
    return f"{_quote(sys.executable)} {_quote(str(root / 'main.py'))} --startup"


def is_enabled() -> bool:
    return _desktop_file().exists()


def set_enabled(enable: bool) -> None:
    path = _desktop_file()
    if not enable:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "[Desktop Entry]\nType=Application\nName=grinpaper\n"
        f"Comment=Wallpaper manager\nExec={exec_command()}\nIcon=grinpaper\n"
        "Terminal=false\nX-GNOME-Autostart-enabled=true\n",
        encoding="utf-8",
    )


def refresh() -> None:
    """Update an existing entry that points to an outdated location."""
    if is_enabled():
        set_enabled(True)
