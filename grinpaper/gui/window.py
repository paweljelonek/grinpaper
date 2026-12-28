import logging
import os
import subprocess
import threading
from collections.abc import Callable

from gi.repository import GdkPixbuf, GLib, Gtk

from .. import autostart, info, monitors
from ..backends import BackendError
from ..config import Config
from ..manager import Manager
from .about import show_about
from .message_bar import MessageBar
from .monitor_row import MonitorRow
from .update_bar import UpdateBar

log = logging.getLogger(__name__)


class AppWindow(Gtk.ApplicationWindow):
    def __init__(
        self, app: Gtk.Application, config: Config, manager: Manager, note: str | None = None
    ) -> None:
        super().__init__(application=app, title=info.NAME)
        self.config = config
        self.manager = manager
        self._busy = False
        self._rows: list[MonitorRow] = []
        self.set_default_size(950, 560)
        self.connect("delete-event", lambda *_: self.hide_on_delete())
        try:
            self.set_default_icon(
                GdkPixbuf.Pixbuf.new_from_file_at_scale(str(info.ICON_PNG), 128, 128, True)
            )
        except GLib.Error as e:
            log.warning("Cannot load the window icon: %s", e.message)

        self._build()
        self._load_monitors()
        self._fill_backends()
        self._backend_changed(note)
        self._update_bar.check_if_due()

    # ---- Layout ----------------------------------------------------------

    def _build(self) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(box)
        box.pack_start(self._build_menu(), False, False, 0)

        self._message_bar = MessageBar()
        self._update_bar = UpdateBar(self.config, self._message_bar.show_message)
        box.pack_start(self._update_bar, False, False, 0)
        box.pack_start(self._message_bar, False, False, 0)

        backend_box = Gtk.Box(spacing=8, margin=10)
        backend_box.pack_start(Gtk.Label(label="Set wallpapers with:"), False, False, 0)
        # Columns: id, label, selectable
        self._backend_store = Gtk.ListStore(str, str, bool)
        self._backend_combo = Gtk.ComboBox(model=self._backend_store, id_column=0)
        cell = Gtk.CellRendererText()
        self._backend_combo.pack_start(cell, True)
        self._backend_combo.add_attribute(cell, "text", 1)
        self._backend_combo.add_attribute(cell, "sensitive", 2)
        self._backend_handler = self._backend_combo.connect("changed", self._on_backend_selected)
        backend_box.pack_start(self._backend_combo, False, False, 0)
        self._spinner = Gtk.Spinner()
        backend_box.pack_start(self._spinner, False, False, 0)
        box.pack_start(backend_box, False, False, 0)

        self._monitors_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        scroll = Gtk.ScrolledWindow(margin_start=10, margin_end=10)
        scroll.add(self._monitors_box)
        box.pack_start(scroll, True, True, 0)

        buttons = Gtk.Box(spacing=12, margin=12, halign=Gtk.Align.CENTER, homogeneous=True)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _b: self.hide())
        self._apply_button = Gtk.Button(label="Apply")
        self._apply_button.get_style_context().add_class("suggested-action")
        self._apply_button.connect("clicked", lambda _b: self._on_apply())
        for button in (cancel, self._apply_button):
            button.set_size_request(120, 36)
            buttons.pack_start(button, True, True, 0)
        box.pack_start(buttons, False, False, 0)
        box.show_all()

    def _build_menu(self) -> Gtk.MenuBar:
        def submenu(title: str, *items: Gtk.MenuItem) -> None:
            menu = Gtk.Menu()
            for item in items:
                menu.append(item)
            top = Gtk.MenuItem(label=title)
            top.set_submenu(menu)
            bar.append(top)

        def action(label: str, callback: Callable[[], None]) -> Gtk.MenuItem:
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda _i: callback())
            return item

        def check(label: str, active: bool, callback: Callable[[bool], None]) -> Gtk.MenuItem:
            item = Gtk.CheckMenuItem(label=label, active=active)
            item.connect("toggled", lambda i: callback(i.get_active()))
            return item

        bar = Gtk.MenuBar()
        self._startup_apply_item = check(
            "Apply wallpapers on startup",
            self.config.get("apply_on_startup", True),
            lambda on: self.config.set("apply_on_startup", on),
        )
        self._startup_apply_item.set_sensitive(autostart.is_enabled())
        submenu("File", action("Quit", self.quit_app))
        submenu(
            "Preferences",
            check("Run on system startup", autostart.is_enabled(), self._on_autostart),
            self._startup_apply_item,
            check(
                "Check for updates on startup",
                self.config.get("check_updates", True),
                lambda on: self.config.set("check_updates", on),
            ),
        )
        submenu(
            "Help",
            action("Check for Updates", lambda: self._update_bar.check(manual=True)),
            action("About", self.show_about),
        )
        return bar

    def _load_monitors(self) -> None:
        try:
            found = monitors.get_monitors()
            problem = "" if found else "No monitors found."
        except (OSError, subprocess.SubprocessError) as e:  # e.g. xrandr missing
            found, problem = [], f"Cannot list monitors: {e}"
        if problem:
            self._monitors_box.pack_start(Gtk.Label(label=problem, visible=True), True, True, 0)
        self._apply_button.set_sensitive(bool(found))
        for monitor in found:
            image_path, mode = self.config.monitor(monitor.name)
            row = MonitorRow(monitor, image_path, mode, self._browse)
            row.show_all()
            self._monitors_box.pack_start(row, False, False, 0)
            self._rows.append(row)

    # ---- Backends --------------------------------------------------------

    def _fill_backends(self) -> None:
        with self._backend_combo.handler_block(self._backend_handler):
            self._backend_store.clear()
            for backend in self.manager.backends:
                reason = self.manager.reasons[backend.id]
                label = f"{backend.id} ({reason})" if reason else backend.id
                self._backend_store.append([backend.id, label, reason is None])
            self._select_current_backend()

    def _select_current_backend(self) -> None:
        with self._backend_combo.handler_block(self._backend_handler):
            current = self.manager.current
            self._backend_combo.set_active_id(current.id if current else None)

    def _backend_changed(self, *notes: str | None) -> None:
        backend = self.manager.current
        if backend is None:
            return
        for row in self._rows:
            row.set_backend(backend)
        messages = [*notes, *(row.unsupported_note(backend) for row in self._rows)]
        self._message_bar.show_message("\n".join(dict.fromkeys(m for m in messages if m)))

    def _on_backend_selected(self, combo: Gtk.ComboBox) -> None:
        backend_id = combo.get_active_id()
        if backend_id is None or self._busy:
            return
        self._run(
            lambda: self.manager.switch(backend_id), lambda notes: self._backend_changed(*notes)
        )

    def _run(
        self, job: Callable[[], list[str]], on_success: Callable[[list[str]], None] | None = None
    ) -> None:
        """Run a job that may block in a thread, reporting errors in the window."""
        if self._busy:
            return
        self._set_busy(True)

        def finish(notes: list[str], error: str) -> bool:
            self._set_busy(False)
            self._select_current_backend()
            if error:
                self._message_bar.show_message(error, Gtk.MessageType.ERROR)
            elif on_success:
                on_success(notes)
            else:
                self._message_bar.show_message("\n".join(notes))
            return False

        def worker() -> None:
            notes: list[str] = []
            error = ""
            try:
                notes = job()
            except BackendError as e:
                error = str(e)
            except Exception as e:  # keep the window usable whatever happens
                log.exception("Unexpected error")
                error = f"Unexpected error: {e!r}"
            GLib.idle_add(finish, notes, error)

        # Not a daemon thread: quitting waits until started helpers are recorded
        threading.Thread(target=worker).start()

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._backend_combo.set_sensitive(not busy)
        self._apply_button.set_sensitive(not busy and bool(self._rows))
        self._spinner.props.active = busy

    # ---- Actions ---------------------------------------------------------

    def _on_apply(self) -> None:
        chosen = [row.wallpaper() for row in self._rows]
        for w in chosen:
            self.config.set_monitor(w.monitor, w.image_path, w.mode)
        self.config.save()
        self._run(lambda: self.manager.apply([w for w in chosen if w.image_path]))

    def apply_saved(self) -> None:
        """Used after login. Images that are gone (e.g. unmounted) are skipped."""

        def job() -> list[str]:
            saved = self.manager.saved_wallpapers()
            return self.manager.apply([w for w in saved if os.path.isfile(w.image_path)])

        if self.manager.current:
            self._run(job)

    def _browse(self, entry: Gtk.Entry) -> None:
        dialog = Gtk.FileChooserDialog(
            title="Select wallpaper", transient_for=self, action=Gtk.FileChooserAction.OPEN
        )
        dialog.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Open", Gtk.ResponseType.OK)
        dialog.set_current_folder(self.config.get("last_directory") or os.path.expanduser("~"))
        images = Gtk.FileFilter()
        images.set_name("Image files")
        for extension in self.manager.current.extensions if self.manager.current else ():
            images.add_pattern(f"*.{extension}")
            images.add_pattern(f"*.{extension.upper()}")
        everything = Gtk.FileFilter()
        everything.set_name("All files")
        everything.add_pattern("*")
        dialog.add_filter(images)
        dialog.add_filter(everything)
        if dialog.run() == Gtk.ResponseType.OK:
            entry.set_text(dialog.get_filename())
            self.config.set("last_directory", os.path.dirname(dialog.get_filename()))
        dialog.destroy()

    def _on_autostart(self, enabled: bool) -> None:
        try:
            autostart.set_enabled(enabled)
        except OSError as e:
            self._message_bar.show_message(f"Cannot change autostart: {e}", Gtk.MessageType.ERROR)
        self._startup_apply_item.set_sensitive(autostart.is_enabled())

    # ---- Window ----------------------------------------------------------

    def show_window(self) -> None:
        if not self._busy:
            before = self.manager.current
            note = self.manager.refresh()
            self._fill_backends()
            if self.manager.current is None:
                self._message_bar.show_message(
                    "No wallpaper program is available.\n" + self.manager.unavailable_summary(),
                    Gtk.MessageType.ERROR,
                )
            elif self.manager.current is not before:
                self._backend_changed(note)
        self.present()

    def show_about(self) -> None:
        show_about(self)

    def quit_app(self) -> None:
        self.get_application().quit()
