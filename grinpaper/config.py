from . import jsonfile, paths

DEFAULT_MODE = "zoom"


class Config:
    def __init__(self):
        self.path = paths.config_dir() / "config.json"
        self.data = jsonfile.load(self.path)
        for key in ("backend", "monitors"):
            if not isinstance(self.data.get(key), dict):
                self.data[key] = {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def backend(self, session):
        return self.data["backend"].get(session)

    def set_backend(self, session, backend_id):
        self.data["backend"][session] = backend_id
        self.save()

    def monitor(self, name):
        """Return (image_path, mode) saved for a monitor."""
        entry = self.data["monitors"].get(name)
        if not isinstance(entry, dict):
            entry = {}
        return entry.get("image_path") or "", entry.get("mode") or DEFAULT_MODE

    def set_monitor(self, name, image_path, mode):
        self.data["monitors"][name] = {"image_path": image_path, "mode": mode}

    def save(self):
        jsonfile.save(self.path, self.data)
