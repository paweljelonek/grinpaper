from grinpaper.backends import Backend, BackendError


class FakeBackend(Backend):
    def __init__(self, name, modes=("zoom", "tile")):
        self.id = name
        self.modes = dict.fromkeys(modes, "")
        self.reason = self.error = self.note = None
        self.applied = []
        self.stopped = 0

    def unavailable_reason(self):
        return self.reason

    def apply(self, wallpapers):
        if self.error:
            raise BackendError(self.error)
        self.applied.append(wallpapers)

    def stop(self):
        self.stopped += 1
        return self.note
