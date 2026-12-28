from pathlib import Path

NAME = "grinpaper"
APP_ID = "io.github.paweljelonek.grinpaper"
VERSION = "0.1.0"
AUTHOR = "Pawel Jelonek"
URL = "https://github.com/paweljelonek/grinpaper"
RELEASES_URL = URL + "/releases"
RELEASES_API = "https://api.github.com/repos/paweljelonek/grinpaper/releases/latest"

PACKAGE_DIR = Path(__file__).resolve().parent
ICON_PNG = PACKAGE_DIR / "assets" / "grinpaper.png"
TRAY_SVG = PACKAGE_DIR / "assets" / "grinpaper-tray.svg"


def license_text() -> str:
    try:
        return (PACKAGE_DIR.parent / "LICENSE").read_text(encoding="utf-8")
    except OSError:
        return "MIT License"
