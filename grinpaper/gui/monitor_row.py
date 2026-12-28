import os
from collections.abc import Callable

from gi.repository import GdkPixbuf, GLib, Gtk

from ..backends import MODES, Backend, Wallpaper
from ..monitors import Monitor

PREVIEW_SIZE = (256, 144)


class MonitorRow(Gtk.Frame):
    """Image, scaling mode and preview of one monitor."""

    def __init__(
        self, monitor: Monitor, image_path: str, mode: str, on_browse: Callable[[Gtk.Entry], None]
    ) -> None:
        super().__init__()
        self.monitor = monitor
        self._wanted_mode = mode  # kept when a backend cannot do it

        row = Gtk.Box(spacing=6, margin_start=8, margin_end=8, margin_top=6, margin_bottom=6)
        self.add(row)

        name = GLib.markup_escape_text(monitor.name)
        label = Gtk.Label(xalign=0, width_chars=16)
        label.set_markup(f"<b>{name}</b>\n{monitor.resolution}")
        row.pack_start(label, False, False, 0)

        self.path_entry = Gtk.Entry(
            text=image_path, placeholder_text="Select image…", valign=Gtk.Align.CENTER
        )
        row.pack_start(self.path_entry, True, True, 0)

        browse = Gtk.Button(label="Browse…", valign=Gtk.Align.CENTER)
        browse.connect("clicked", lambda _b: on_browse(self.path_entry))
        row.pack_start(browse, False, False, 0)

        self._mode_combo = Gtk.ComboBoxText(valign=Gtk.Align.CENTER)
        self._mode_handler = self._mode_combo.connect("changed", self._on_mode_changed)
        row.pack_start(self._mode_combo, False, False, 0)

        clear = Gtk.Button(label="Clear", valign=Gtk.Align.CENTER)
        clear.connect("clicked", lambda _b: self.path_entry.set_text(""))
        row.pack_start(clear, False, False, 0)

        self._preview = Gtk.Image()
        self._preview.set_size_request(*PREVIEW_SIZE)
        frame = Gtk.Frame()
        frame.add(self._preview)
        row.pack_start(frame, False, False, 0)

        self.path_entry.connect("changed", lambda _e: self._update_preview())
        self._update_preview()

    def _on_mode_changed(self, combo: Gtk.ComboBoxText) -> None:
        self._wanted_mode = combo.get_active_id()

    def set_backend(self, backend: Backend) -> None:
        """Offer only the modes the backend supports."""
        with self._mode_combo.handler_block(self._mode_handler):
            self._mode_combo.remove_all()
            for mode in MODES:
                if mode in backend.modes:
                    self._mode_combo.append(mode, mode)
            self._mode_combo.set_active_id(backend.supported_mode(self._wanted_mode))

    def unsupported_note(self, backend: Backend) -> str | None:
        if self._wanted_mode in backend.modes or not self.path_entry.get_text():
            return None
        return backend.mode_note(self._wanted_mode, self.monitor.name)

    def wallpaper(self) -> Wallpaper:
        return Wallpaper(
            self.monitor.name, self.path_entry.get_text().strip(), self._mode_combo.get_active_id()
        )

    def _update_preview(self) -> None:
        path = os.path.expanduser(self.path_entry.get_text().strip())
        if not os.path.isfile(path):
            self._preview.clear()
            return
        try:
            self._preview.set_from_pixbuf(
                GdkPixbuf.Pixbuf.new_from_file_at_scale(path, *PREVIEW_SIZE, True)
            )
        except GLib.Error:
            self._preview.set_from_icon_name("image-missing", Gtk.IconSize.DIALOG)
