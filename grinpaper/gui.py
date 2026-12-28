import os
import threading
import time
import urllib.error
import webbrowser

from gi.repository import GdkPixbuf, GLib, Gtk

from . import autostart, info, monitors, updates
from .backends import MODES, BackendError, Wallpaper

PREVIEW_SIZE = (256, 144)


class MonitorRow(Gtk.Frame):
    def __init__(self, monitor, image_path, mode, on_browse):
        super().__init__()
        self.monitor = monitor
        self._wanted_mode = mode  # kept when a backend cannot do it

        row = Gtk.Box(spacing=6, margin_start=8, margin_end=8, margin_top=6, margin_bottom=6)
        self.add(row)

        name = GLib.markup_escape_text(monitor.name)
        label = Gtk.Label(xalign=0, width_chars=16)
        label.set_markup(f"<b>{name}</b>\n{monitor.resolution}")
        row.pack_start(label, False, False, 0)

        self.path_entry = Gtk.Entry(text=image_path, placeholder_text="Select image…",
                                    valign=Gtk.Align.CENTER)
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

    def _on_mode_changed(self, combo):
        self._wanted_mode = combo.get_active_id()

    def set_backend(self, backend):
        """Offer only the modes the backend supports."""
        with self._mode_combo.handler_block(self._mode_handler):
            self._mode_combo.remove_all()
            for mode in MODES:
                if mode in backend.modes:
                    self._mode_combo.append(mode, mode)
            self._mode_combo.set_active_id(backend.supported_mode(self._wanted_mode))

    def unsupported_note(self, backend):
        mode = backend.supported_mode(self._wanted_mode)
        if mode == self._wanted_mode or not self.path_entry.get_text():
            return None
        return (f"{backend.id} does not support “{self._wanted_mode}”, "
                f"using “{mode}” on {self.monitor.name}.")

    def wallpaper(self):
        return Wallpaper(self.monitor.name, self.path_entry.get_text().strip(),
                         self._mode_combo.get_active_id())

    def _update_preview(self):
        path = os.path.expanduser(self.path_entry.get_text().strip())
        if not os.path.isfile(path):
            self._preview.clear()
            return
        try:
            self._preview.set_from_pixbuf(
                GdkPixbuf.Pixbuf.new_from_file_at_scale(path, *PREVIEW_SIZE, True))
        except GLib.Error:
            self._preview.set_from_icon_name("image-missing", Gtk.IconSize.DIALOG)


class AppWindow(Gtk.ApplicationWindow):
    def __init__(self, app, config, manager, note=None):
        super().__init__(application=app, title=info.NAME)
        self.config = config
        self.manager = manager
        self._busy = False
        self._rows = []
        self.set_default_size(950, 560)
        self.connect("delete-event", lambda *_: self.hide_on_delete())
        try:
            self.set_default_icon(
                GdkPixbuf.Pixbuf.new_from_file_at_scale(str(info.ICON_PNG), 128, 128, True))
        except GLib.Error as e:
            print(f"Cannot load the window icon: {e.message}")

        self._build()
        self._load_monitors()
        self._fill_backends()
        self._backend_changed(note)

        last_check = config.get("last_update_check", 0)
        if config.get("check_updates", True) and time.time() - last_check >= updates.CHECK_INTERVAL:
            self._check_for_updates(manual=False)

    # ---- Layout ----------------------------------------------------------

    def _build(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(box)
        box.pack_start(self._build_menu(), False, False, 0)

        self._update_url = info.RELEASES_URL
        self._update_bar, self._update_label = self._build_bar(Gtk.MessageType.INFO)
        self._update_bar.add_button("Download", Gtk.ResponseType.ACCEPT)
        self._update_bar.connect("response", self._on_update_response)
        box.pack_start(self._update_bar, False, False, 0)
        self._message_bar, self._message_label = self._build_bar(Gtk.MessageType.INFO)
        self._message_bar.connect("response", lambda bar, _r: bar.hide())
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

    @staticmethod
    def _build_bar(kind):
        bar = Gtk.InfoBar(message_type=kind, show_close_button=True, no_show_all=True)
        label = Gtk.Label(xalign=0, wrap=True, selectable=True)
        label.show()
        bar.get_content_area().pack_start(label, True, True, 0)
        return bar, label

    def _build_menu(self):
        def submenu(title, *items):
            menu = Gtk.Menu()
            for item in items:
                menu.append(item)
            top = Gtk.MenuItem(label=title)
            top.set_submenu(menu)
            bar.append(top)

        def action(label, callback):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda _i: callback())
            return item

        def check(label, active, callback):
            item = Gtk.CheckMenuItem(label=label, active=active)
            item.connect("toggled", lambda i: callback(i.get_active()))
            return item

        bar = Gtk.MenuBar()
        self._startup_apply_item = check(
            "Apply wallpapers on startup", self.config.get("apply_on_startup", True),
            lambda on: self.config.set("apply_on_startup", on))
        self._startup_apply_item.set_sensitive(autostart.is_enabled())
        submenu("File", action("Quit", self.quit_app))
        submenu("Preferences",
                check("Run on system startup", autostart.is_enabled(), self._on_autostart),
                self._startup_apply_item,
                check("Check for updates on startup", self.config.get("check_updates", True),
                      lambda on: self.config.set("check_updates", on)))
        submenu("Help",
                action("Check for Updates", lambda: self._check_for_updates(manual=True)),
                action("About", self.show_about))
        return bar

    def _load_monitors(self):
        try:
            found = monitors.get_monitors()
            problem = None if found else "No monitors found."
        except Exception as e:  # e.g. xrandr missing
            found, problem = [], f"Cannot list monitors: {e}"
        if problem:
            self._monitors_box.pack_start(Gtk.Label(label=problem, visible=True), True, True, 0)
        self._apply_button.set_sensitive(bool(found))
        for monitor in found:
            row = MonitorRow(monitor, *self.config.monitor(monitor.name), self._browse)
            row.show_all()
            self._monitors_box.pack_start(row, False, False, 0)
            self._rows.append(row)

    # ---- Backends --------------------------------------------------------

    def _fill_backends(self):
        with self._backend_combo.handler_block(self._backend_handler):
            self._backend_store.clear()
            for backend in self.manager.backends:
                reason = self.manager.reasons[backend.id]
                label = f"{backend.id} ({reason})" if reason else backend.id
                self._backend_store.append([backend.id, label, reason is None])
            self._select_current_backend()

    def _select_current_backend(self):
        with self._backend_combo.handler_block(self._backend_handler):
            current = self.manager.current
            self._backend_combo.set_active_id(current.id if current else None)

    def _backend_changed(self, *notes):
        backend = self.manager.current
        if backend is None:
            return
        for row in self._rows:
            row.set_backend(backend)
        notes = [*notes, *(row.unsupported_note(backend) for row in self._rows)]
        self._show_message("\n".join(dict.fromkeys(n for n in notes if n)))

    def _on_backend_selected(self, combo):
        backend_id = combo.get_active_id()
        if backend_id is None or self._busy:
            return
        self._run(lambda: self.manager.switch(backend_id),
                  lambda notes: self._backend_changed(*notes))

    def _run(self, job, on_success=None):
        """Run a job that may block in a thread, reporting errors in the window."""
        if self._busy:
            return
        self._set_busy(True)

        def finish(notes, error):
            self._set_busy(False)
            self._select_current_backend()
            if error:
                self._show_message(error, Gtk.MessageType.ERROR)
            elif on_success:
                on_success(notes)
            else:
                self._show_message("\n".join(notes))
            return False

        def worker():
            notes, error = [], None
            try:
                notes = job()
            except BackendError as e:
                error = str(e)
            except Exception as e:
                error = f"Unexpected error: {e!r}"
            GLib.idle_add(finish, notes, error)

        # Not a daemon thread: quitting waits until started helpers are recorded
        threading.Thread(target=worker).start()

    def _set_busy(self, busy):
        self._busy = busy
        self._backend_combo.set_sensitive(not busy)
        self._apply_button.set_sensitive(not busy and bool(self._rows))
        self._spinner.props.active = busy

    def _show_message(self, text, kind=Gtk.MessageType.INFO):
        if not text:
            self._message_bar.hide()
            return
        if kind == Gtk.MessageType.ERROR:
            print(text)
        self._message_bar.set_message_type(kind)
        self._message_label.set_text(text)
        self._message_bar.show()

    # ---- Actions ---------------------------------------------------------

    def _on_apply(self):
        chosen = [row.wallpaper() for row in self._rows]
        for w in chosen:
            self.config.set_monitor(w.monitor, w.image_path, w.mode)
        self.config.save()
        self._run(lambda: self.manager.apply([w for w in chosen if w.image_path]))

    def apply_saved(self):
        """Used after login. Images that are gone (e.g. unmounted) are skipped."""
        def job():
            saved = self.manager.saved_wallpapers()
            return self.manager.apply([w for w in saved if os.path.isfile(w.image_path)])
        if self.manager.current:
            self._run(job)

    def _browse(self, entry):
        dialog = Gtk.FileChooserDialog(title="Select wallpaper", transient_for=self,
                                       action=Gtk.FileChooserAction.OPEN)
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

    def _on_autostart(self, enabled):
        try:
            autostart.set_enabled(enabled)
        except OSError as e:
            self._show_message(f"Cannot change autostart: {e}", Gtk.MessageType.ERROR)
        self._startup_apply_item.set_sensitive(autostart.is_enabled())

    # ---- Updates ---------------------------------------------------------

    def _check_for_updates(self, manual):
        def worker():
            version = url = error = None
            try:
                version, url = updates.fetch_latest_release()
            except urllib.error.HTTPError as e:
                error = "No release has been published yet." if e.code == 404 else str(e)
            except Exception as e:
                error = str(e)
            GLib.idle_add(self._on_update_result, manual, version, url, error)

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_result(self, manual, version, url, error):
        if error is None:
            self.config.set("last_update_check", int(time.time()))
        if version and updates.is_newer(version, info.VERSION):
            self._update_url = url or info.RELEASES_URL
            self._update_label.set_text(
                f"Version {version} is available (you have {info.VERSION}).")
            self._update_bar.show()
        elif manual and error:
            self._show_message(f"Could not check for updates: {error}", Gtk.MessageType.WARNING)
        elif manual:
            self._show_message(f"You are using the latest version ({info.VERSION}).")
        return False

    def _on_update_response(self, bar, response):
        if response == Gtk.ResponseType.ACCEPT:
            webbrowser.open(self._update_url)
        bar.hide()

    # ---- Window ----------------------------------------------------------

    def show_window(self):
        if not self._busy:
            before = self.manager.current
            note = self.manager.refresh()
            self._fill_backends()
            if self.manager.current is None:
                self._show_message("No wallpaper program is available.\n"
                                   + self.manager.unavailable_summary(), Gtk.MessageType.ERROR)
            elif self.manager.current is not before:
                self._backend_changed(note)
        self.present()

    def show_about(self):
        dialog = Gtk.Dialog(title="About grinpaper", modal=True, resizable=False)
        if self.get_visible():
            dialog.set_transient_for(self)
        box = dialog.get_content_area()
        box.set_spacing(10)
        box.set_border_width(16)
        try:
            box.add(Gtk.Image.new_from_pixbuf(
                GdkPixbuf.Pixbuf.new_from_file_at_scale(str(info.ICON_PNG), 96, 96, True)))
        except GLib.Error:
            pass
        text = Gtk.Label(justify=Gtk.Justification.CENTER)
        text.set_markup(
            f"<span size='x-large' weight='bold'>{info.NAME}</span>\n{info.VERSION}\n\n"
            "A different wallpaper on each monitor, on X11 and Wayland.\n"
            "A frontend for xwallpaper, swaybg and awww.\n\n"
            f"<a href='{info.URL}'>{info.URL}</a>\n\n© 2026 {info.AUTHOR}")
        box.add(text)
        license_label = Gtk.Label(label=info.license_text(), selectable=True, margin=8)
        scroll = Gtk.ScrolledWindow(min_content_height=220, min_content_width=560)
        scroll.add(license_label)
        expander = Gtk.Expander(label="MIT License")
        expander.add(scroll)
        box.add(expander)
        dialog.add_button("Close", Gtk.ResponseType.CLOSE)
        dialog.set_default_response(Gtk.ResponseType.CLOSE)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def quit_app(self):
        self.get_application().quit()
