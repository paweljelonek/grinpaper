"""Drives the real widgets with fake backends. Needs a display, e.g. xvfb-run."""

import time

import gi
import pytest

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gtk  # noqa: E402

if not Gtk.init_check()[0]:
    pytest.skip("no display", allow_module_level=True)

from grinpaper import instance, monitors, session, tray, updates  # noqa: E402
from grinpaper.config import Config  # noqa: E402
from grinpaper.gui import AppWindow  # noqa: E402
from grinpaper.gui import update_bar as update_bar_module  # noqa: E402
from grinpaper.info import ICON_PNG  # noqa: E402
from grinpaper.manager import Manager  # noqa: E402
from grinpaper.monitors import Monitor  # noqa: E402

from .fakes import FakeBackend  # noqa: E402


def pump(until, timeout=5):
    deadline = time.monotonic() + timeout
    while not until():
        assert time.monotonic() < deadline, "timed out"
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.005)


class Harness:
    def __init__(self):
        self.one = FakeBackend("one")
        self.two = FakeBackend("two", modes=("zoom",))
        self.gone = FakeBackend("gone")
        self.gone.reason = "not installed"
        self.config = Config()
        self.config.data["check_updates"] = False
        self.config.set_monitor("DP-1", str(ICON_PNG), "tile")
        self.manager = Manager(self.config, (self.one, self.two, self.gone))
        self.window = AppWindow(None, self.config, self.manager, self.manager.initial_note)

    def select(self, backend_id):
        self.window._backend_combo.set_active_id(backend_id)
        self.wait()

    def apply(self):
        self.window._apply_button.clicked()
        self.wait()

    def wait(self):
        pump(lambda: not self.window._busy)

    @property
    def message(self):
        return self.window._message_bar.text

    @property
    def row(self):
        return self.window._rows[0]


@pytest.fixture
def gui(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(session, "current", lambda: session.WAYLAND)
    monkeypatch.setattr(monitors, "get_monitors", lambda: [Monitor("DP-1", "1920x1080")])
    monkeypatch.setattr(AppWindow, "present", lambda self: None)  # nothing pops up
    harness = Harness()
    yield harness
    harness.window.destroy()


def test_unavailable_backend_is_listed_but_not_selectable(gui):
    rows = [tuple(row) for row in gui.window._backend_store]
    assert rows == [
        ("one", "one", True),
        ("two", "two", True),
        ("gone", "gone (not installed)", False),
    ]


def test_switching_replaces_unsupported_mode_and_back(gui):
    gui.select("two")
    assert gui.manager.current is gui.two
    assert gui.row.wallpaper().mode == "zoom"
    assert "does not support “tile”" in gui.message
    gui.select("one")
    assert gui.row.wallpaper().mode == "tile"
    assert gui.message == ""


def test_failed_switch_restores_the_selection(gui):
    gui.two.error = "boom"
    gui.select("two")
    assert gui.window._backend_combo.get_active_id() == "one"
    assert gui.message == "boom"


def test_apply_saves_and_applies(gui):
    gui.apply()
    assert [w.monitor for w in gui.one.applied[-1]] == ["DP-1"]
    gui.row.path_entry.set_text("")
    gui.apply()
    assert gui.one.applied[-1] == []
    assert Config().monitor("DP-1") == ("", "tile")


def test_apply_reports_missing_file(gui):
    gui.row.path_entry.set_text("/nope.png")
    gui.apply()
    assert gui.message == "File not found: /nope.png"


def test_startup_skips_missing_images(gui):
    gui.config.set_monitor("DP-1", "/nope.png", "zoom")
    gui.window.apply_saved()
    gui.wait()
    assert gui.one.applied == [[]]
    assert gui.message == ""


def test_showing_the_window_detects_changes(gui):
    gui.one.reason = "not installed"
    gui.window.show_window()
    assert gui.manager.current is gui.two
    assert "one is unavailable" in gui.message
    gui.two.reason = "not installed"
    gui.window.show_window()
    assert "No wallpaper program is available" in gui.message
    gui.apply()
    assert gui.message == "No wallpaper program is available"


def test_update_bar(gui, monkeypatch):
    bar = gui.window._update_bar
    monkeypatch.setattr(updates, "fetch_latest_release", lambda: ("99.0", "https://example.org"))
    bar.check(manual=False)
    pump(lambda: "99.0" in bar.text)
    opened = []
    monkeypatch.setattr(update_bar_module.webbrowser, "open", opened.append)
    bar.response(Gtk.ResponseType.ACCEPT)
    assert opened == ["https://example.org"]
    assert bar.text == ""


def test_manual_update_check_reports_errors(gui, monkeypatch):
    def offline():
        raise OSError("offline")

    monkeypatch.setattr(updates, "fetch_latest_release", offline)
    gui.window._update_bar.check(manual=True)
    pump(lambda: gui.message == "Could not check for updates: offline")


def test_works_without_tray_library(gui, monkeypatch):
    monkeypatch.setattr(tray, "AppIndicator", None)
    assert tray.create(gui.window) is None


def test_second_instance_wakes_the_first(gui):
    assert not instance.notify_running(b"show")
    shown = []
    server = instance.listen(lambda: shown.append(True))
    assert instance.notify_running(b"ping")
    assert instance.notify_running(b"show")
    pump(lambda: shown)
    assert shown == [True]
    server.close()
