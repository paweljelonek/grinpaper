import json

from grinpaper import monitors
from grinpaper.monitors import Monitor


def test_xrandr():
    text = ("Screen 0: minimum 320 x 200, current 3840 x 1200, maximum 16384 x 16384\n"
            "eDP-1 connected primary 1920x1080+1920+120 (normal left) 293mm x 165mm\n"
            "   1920x1080     60.00*+\n"
            "DP-1 disconnected (normal left)\n"
            "DP-2 connected (normal left)\n"
            "HDMI-1 connected 1080x1920+0+0 left (normal left) 340mm x 220mm\n")
    assert monitors.parse_xrandr(text) == [Monitor("eDP-1", "1920x1080"),
                                           Monitor("HDMI-1", "1080x1920")]


def test_sway():
    text = json.dumps([
        {"name": "DP-1", "active": True, "current_mode": {"width": 2560, "height": 1440}},
        {"name": "DP-2", "active": False}])
    assert monitors.parse_sway(text) == [Monitor("DP-1", "2560x1440")]


def test_hyprland():
    text = json.dumps([{"name": "DP-1", "width": 2560, "height": 1440, "disabled": False}])
    assert monitors.parse_hyprland(text) == [Monitor("DP-1", "2560x1440")]


def test_wlr_randr():
    text = ('DP-1 "Dell"\n  Enabled: yes\n  Modes:\n'
            "    1920x1080 px, 60.000000 Hz\n"
            "    2560x1440 px, 59.951000 Hz (preferred, current)\n"
            'eDP-1 "Laptop"\n  Enabled: no\n  Modes:\n    1920x1080 px, 60 Hz (preferred)\n')
    assert monitors.parse_wlr_randr(text) == [Monitor("DP-1", "2560x1440")]


def test_sysfs(tmp_path):
    for name, enabled in (("card1-DP-1", "enabled"), ("card1-eDP-1", "disabled")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "enabled").write_text(enabled + "\n")
        (tmp_path / name / "modes").write_text("2560x1600\n1920x1080\n")
    assert monitors.read_sysfs(tmp_path) == [Monitor("DP-1", "2560x1600")]


def test_falls_through_failing_sources(monkeypatch):
    def broken():
        raise OSError
    monkeypatch.setattr(monitors.session, "current", lambda: "wayland")
    monkeypatch.setattr(monitors, "_wayland_sources",
                        lambda: [broken, lambda: [], lambda: [Monitor("DP-1", "1x1")]])
    assert monitors.get_monitors() == [Monitor("DP-1", "1x1")]
