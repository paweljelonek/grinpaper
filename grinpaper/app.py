import logging
import signal
import socket
import sys
from typing import Any

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from . import autostart, info, instance, tray  # noqa: E402
from .config import Config  # noqa: E402
from .gui import AppWindow  # noqa: E402
from .manager import Manager  # noqa: E402

log = logging.getLogger(__name__)

STARTUP_DELAY = 3  # seconds for the desktop to finish drawing its own background


class App(Gtk.Application):
    def __init__(self, config: Config, manager: Manager, startup: bool) -> None:
        # Uniqueness is handled by instance.py, which needs no D-Bus
        super().__init__(application_id=info.APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self._config = config
        self._manager = manager
        self._startup = startup
        self._window: AppWindow | None = None
        self._server: socket.socket | None = None
        self._tray: Any = None  # an AppIndicator, referenced so it is not freed

    def do_activate(self) -> None:
        if self._window:
            return
        self._window = AppWindow(self, self._config, self._manager, self._manager.initial_note)
        self._server = instance.listen(self._window.show_window)
        self._tray = tray.create(self._window)
        self.hold()  # stay alive while the window is hidden
        if not self._startup:
            self._window.show_window()
        elif self._config.get("apply_on_startup", True):
            GLib.timeout_add_seconds(STARTUP_DELAY, self._window.apply_saved)


def _notify(title: str, body: str) -> None:
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
            "org.freedesktop.Notifications",
            "/org/freedesktop/Notifications",
            "org.freedesktop.Notifications",
            "Notify",
            GLib.Variant(
                "(susssasa{sv}i)", (info.NAME, 0, str(info.ICON_PNG), title, body, [], {}, -1)
            ),
            None,
            Gio.DBusCallFlags.NONE,
            5000,
        )
    except GLib.Error as e:
        log.warning("Cannot send a notification: %s", e.message)


def _report_no_backend(manager: Manager, startup: bool) -> None:
    title = "No wallpaper program available"
    body = manager.unavailable_summary()
    log.error("%s\n%s", title, body)
    if startup:
        _notify(title, body)
        return
    dialog = Gtk.MessageDialog(
        message_type=Gtk.MessageType.ERROR,
        title=info.NAME,
        buttons=Gtk.ButtonsType.CLOSE,
        text=title,
    )
    dialog.format_secondary_text(body + "\n\nInstall one that fits your session and try again.")
    dialog.run()
    dialog.destroy()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="grinpaper: %(message)s")
    startup = "--startup" in sys.argv[1:]
    GLib.set_prgname(info.NAME)
    if not Gtk.init_check()[0]:
        log.error("Cannot open a display")
        return 1
    if instance.notify_running(b"ping" if startup else b"show"):
        log.info("Already running")
        return 0
    config = Config()
    manager = Manager(config)
    if manager.current is None:
        _report_no_backend(manager, startup)
        return 1
    autostart.refresh()
    app = App(config, manager, startup)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, app.quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    return int(app.run([sys.argv[0]]))
