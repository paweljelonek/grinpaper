import threading
import time
import urllib.error
import webbrowser
from collections.abc import Callable

from gi.repository import GLib, Gtk

from .. import info, updates
from ..config import Config
from .message_bar import MessageBar


class UpdateBar(MessageBar):
    """Checks for new releases and announces them.

    Results of a manual check that found nothing go to on_message."""

    def __init__(self, config: Config, on_message: Callable[[str, Gtk.MessageType], None]) -> None:
        super().__init__()
        self._config = config
        self._on_message = on_message
        self._url = info.RELEASES_URL
        self.add_button("Download", Gtk.ResponseType.ACCEPT)

    def check_if_due(self) -> None:
        elapsed = time.time() - self._config.get("last_update_check", 0)
        if self._config.get("check_updates", True) and elapsed >= updates.CHECK_INTERVAL:
            self.check(manual=False)

    def check(self, manual: bool) -> None:
        threading.Thread(target=self._fetch, args=(manual,), daemon=True).start()

    def _fetch(self, manual: bool) -> None:
        version = url = error = ""
        try:
            version, url = updates.fetch_latest_release()
        except urllib.error.HTTPError as e:
            error = "No release has been published yet." if e.code == 404 else str(e)
        except (OSError, ValueError) as e:
            error = str(e) or type(e).__name__
        GLib.idle_add(self.on_result, manual, version, url, error)

    def on_result(self, manual: bool, version: str, url: str, error: str) -> bool:
        if not error:
            self._config.set("last_update_check", int(time.time()))
        if version and updates.is_newer(version, info.VERSION):
            self._url = url or info.RELEASES_URL
            self.show_message(f"Version {version} is available (you have {info.VERSION}).")
        elif manual and error:
            self._on_message(f"Could not check for updates: {error}", Gtk.MessageType.WARNING)
        elif manual:
            self._on_message(
                f"You are using the latest version ({info.VERSION}).", Gtk.MessageType.INFO
            )
        return False

    def _on_response(self, bar: Gtk.InfoBar, response: int) -> None:
        if response == Gtk.ResponseType.ACCEPT:
            webbrowser.open(self._url)
        super()._on_response(bar, response)
