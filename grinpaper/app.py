import signal
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from . import autostart, info, instance, tray  # noqa: E402
from .config import Config  # noqa: E402
from .gui import AppWindow  # noqa: E402
from .manager import Manager  # noqa: E402

STARTUP_DELAY = 3  # seconds for the desktop to finish drawing its own background


class App(Gtk.Application):
    def __init__(self, config, manager, note, startup):
        # Uniqueness is handled by instance.py, which needs no D-Bus
        super().__init__(application_id=info.APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self._setup = (config, manager, note)
        self._startup = startup
        self._window = self._server = self._tray = None

    def do_activate(self):
        if self._window:
            return
        self._window = AppWindow(self, *self._setup)
        self._server = instance.listen(self._window.show_window)
        self._tray = tray.create(self._window)
        self.hold()  # stay alive while the window is hidden
        if not self._startup:
            self._window.show_window()
        elif self._setup[0].get("apply_on_startup", True):
            GLib.timeout_add_seconds(STARTUP_DELAY, self._window.apply_saved)


def _notify(title, body):
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
            "org.freedesktop.Notifications", "/org/freedesktop/Notifications",
            "org.freedesktop.Notifications", "Notify",
            GLib.Variant("(susssasa{sv}i)",
                         (info.NAME, 0, str(info.ICON_PNG), title, body, [], {}, -1)),
            None, Gio.DBusCallFlags.NONE, 5000)
    except GLib.Error as e:
        print(f"Cannot send a notification: {e.message}", file=sys.stderr)


def _report_no_backend(manager, startup):
    title = "No wallpaper program available"
    body = manager.unavailable_summary()
    print(f"{title}\n{body}", file=sys.stderr)
    if startup:
        _notify(title, body)
        return
    dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR, title=info.NAME,
                               buttons=Gtk.ButtonsType.CLOSE, text=title)
    dialog.format_secondary_text(body + "\n\nInstall one that fits your session and try again.")
    dialog.run()
    dialog.destroy()


def main():
    startup = "--startup" in sys.argv[1:]
    GLib.set_prgname(info.NAME)
    if not Gtk.init_check()[0]:
        print("grinpaper: cannot open a display", file=sys.stderr)
        return 1
    if instance.notify_running(b"ping" if startup else b"show"):
        print("grinpaper is already running")
        return 0
    config = Config()
    manager = Manager(config)
    if manager.current is None:
        _report_no_backend(manager, startup)
        return 1
    note = manager.initial_note
    autostart.refresh()
    app = App(config, manager, note, startup)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    return app.run([sys.argv[0]])
