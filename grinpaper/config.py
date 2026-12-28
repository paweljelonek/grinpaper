from typing import Any

from . import jsonfile, paths

DEFAULT_MODE = "zoom"


class Config:
    def __init__(self) -> None:
        self.path = paths.config_dir() / "config.json"
        self.data = jsonfile.load(self.path)
        for key in ("backend", "monitors"):
            if not isinstance(self.data.get(key), dict):
                self.data[key] = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value
        self.save()

    def backend(self, session: str | None) -> str | None:
        return self.data["backend"].get(session) if session else None

    def set_backend(self, session: str, backend_id: str) -> None:
        self.data["backend"][session] = backend_id
        self.save()

    def monitor(self, name: str) -> tuple[str, str]:
        """Return (image_path, mode) saved for a monitor."""
        entry = self.data["monitors"].get(name)
        if not isinstance(entry, dict):
            entry = {}
        return entry.get("image_path") or "", entry.get("mode") or DEFAULT_MODE

    def set_monitor(self, name: str, image_path: str, mode: str) -> None:
        self.data["monitors"][name] = {"image_path": image_path, "mode": mode}

    def save(self) -> None:
        jsonfile.save(self.path, self.data)
