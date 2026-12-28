import os
from pathlib import Path


def config_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def config_dir() -> Path:
    return config_home() / "grinpaper"


def runtime_dir() -> Path:
    """Private directory for the socket and the list of started processes."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    path = Path(base) / "grinpaper" if base else config_dir() / "run"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path
