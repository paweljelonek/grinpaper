"""Chooses the backend and applies wallpapers with it. No GUI code here."""
import os

from . import monitors, session
from .backends import BACKENDS, BackendError, Wallpaper


class Manager:
    def __init__(self, config, backends=BACKENDS):
        self.config = config
        self.backends = backends
        self.session = session.current()
        self.reasons = {}
        self.current = None
        self.initial_note = self.refresh()

    def refresh(self):
        """Detect usable backends again. Return a note if the choice changed."""
        self.reasons = {b.id: b.unavailable_reason() for b in self.backends}
        available = self.available()
        wanted = self.current.id if self.current else self.config.backend(self.session)
        match = next((b for b in available if b.id == wanted), None)
        self.current = match or (available[0] if available else None)
        if wanted and self.current and not match:
            reason = self.reasons.get(wanted, "unknown program")
            return f"{wanted} is unavailable ({reason}). Using {self.current.id} instead."
        return None

    def available(self):
        return [b for b in self.backends if self.reasons[b.id] is None]

    def get(self, backend_id):
        return next(b for b in self.backends if b.id == backend_id)

    def unavailable_summary(self):
        return "\n".join(f"{b.id}: {self.reasons[b.id]}" for b in self.backends)

    def saved_wallpapers(self):
        """Saved wallpapers of the monitors that are connected now."""
        result = []
        for monitor in monitors.get_monitors():
            path, mode = self.config.monitor(monitor.name)
            if path:
                result.append(Wallpaper(monitor.name, path, mode))
        return result

    def apply(self, wallpapers, backend=None):
        """Apply with the given (default: current) backend and stop the others.
        Return a list of notes for the user; raise BackendError on failure."""
        backend = backend or self.current
        notes = []
        ready = []
        for w in wallpapers:
            path = os.path.abspath(os.path.expanduser(w.image_path))
            if not os.path.isfile(path):
                raise BackendError(f"File not found: {path}")
            mode = backend.supported_mode(w.mode)
            if mode != w.mode:
                notes.append(f"{backend.id} does not support “{w.mode}”, "
                             f"using “{mode}” on {w.monitor}.")
            ready.append(Wallpaper(w.monitor, path, mode))
        backend.apply(ready)
        if ready:
            notes += [note for b in self.backends if b is not backend and (note := b.stop())]
        return notes

    def switch(self, backend_id):
        """Move to another backend, keeping the previous one if that fails."""
        new = self.get(backend_id)
        previous = self.current
        reason = new.unavailable_reason()
        if reason:
            raise BackendError(f"{new.id}: {reason}")
        try:
            notes = self.apply(self.saved_wallpapers(), new)
        except Exception:
            if new is not previous:
                new.stop()
            raise
        self.current = new
        self.config.set_backend(self.session, new.id)
        return notes
