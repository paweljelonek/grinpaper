import logging
from typing import Any

import gi
from gi.repository import Gtk

from . import info
from .gui import AppWindow

log = logging.getLogger(__name__)

try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator
except (ImportError, ValueError):
    AppIndicator = None


def create(window: AppWindow) -> Any:
    """Return the tray icon, or None when the library is missing.
    Without a tray the window is still reachable by launching the app again."""
    if AppIndicator is None:
        log.warning("AyatanaAppIndicator3 not found, running without a tray icon")
        return None
    menu = Gtk.Menu()
    for label, action in (
        ("Open", window.show_window),
        ("About", window.show_about),
        (None, None),
        ("Exit", window.quit_app),
    ):
        if label is None:
            menu.append(Gtk.SeparatorMenuItem())
            continue
        item = Gtk.MenuItem(label=label)
        item.connect("activate", lambda _item, action=action: action())
        menu.append(item)
    menu.show_all()

    indicator = AppIndicator.Indicator.new(
        info.NAME, str(info.TRAY_SVG), AppIndicator.IndicatorCategory.APPLICATION_STATUS
    )
    indicator.set_title(info.NAME)
    indicator.set_menu(menu)
    indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
    return indicator
