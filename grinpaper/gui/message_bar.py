import logging

from gi.repository import Gtk

log = logging.getLogger(__name__)


class MessageBar(Gtk.InfoBar):
    """A closable message at the top of the window, hidden while empty."""

    def __init__(self) -> None:
        super().__init__(show_close_button=True, no_show_all=True)
        self._label = Gtk.Label(xalign=0, wrap=True, selectable=True, visible=True)
        self.get_content_area().pack_start(self._label, True, True, 0)
        self.connect("response", self._on_response)

    @property
    def text(self) -> str:
        """The message on screen, empty when the bar is hidden."""
        return self._label.get_text() if self.get_visible() else ""

    def show_message(self, text: str, kind: Gtk.MessageType = Gtk.MessageType.INFO) -> None:
        if not text:
            self.hide()
            return
        if kind == Gtk.MessageType.ERROR:
            log.error(text)
        self.set_message_type(kind)
        self._label.set_text(text)
        self.show()

    def _on_response(self, _bar: Gtk.InfoBar, _response: int) -> None:
        self.hide()
