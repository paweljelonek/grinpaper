import subprocess

import pytest

from grinpaper import procs, session
from grinpaper.backends import BACKENDS, MODES, BackendError, Wallpaper, awww, base, swaybg
from grinpaper.backends.xwallpaper import Xwallpaper

PAIR = [Wallpaper("DP-1", "/a b.png", "zoom"), Wallpaper("eDP-1", "/c.png", "max")]


def test_xwallpaper_command():
    assert Xwallpaper().build_command(PAIR) == [
        "xwallpaper",
        "--output",
        "DP-1",
        "--zoom",
        "/a b.png",
        "--output",
        "eDP-1",
        "--maximize",
        "/c.png",
    ]


def test_swaybg_uses_one_process_for_all_monitors():
    assert swaybg.Swaybg().build_command(PAIR) == [
        "swaybg",
        "-o",
        "DP-1",
        "-i",
        "/a b.png",
        "-m",
        "fill",
        "-o",
        "eDP-1",
        "-i",
        "/c.png",
        "-m",
        "fit",
    ]


def test_awww_commands():
    assert awww.Awww().build_commands(PAIR) == [
        ["awww", "img", "-o", "DP-1", "--resize", "crop", "/a b.png"],
        ["awww", "img", "-o", "eDP-1", "--resize", "fit", "/c.png"],
    ]


def test_only_awww_lacks_a_mode():
    missing = {b.id: set(MODES) - set(b.modes) for b in BACKENDS}
    assert missing == {"xwallpaper": set(), "swaybg": set(), "awww": {"tile"}}
    assert awww.Awww().supported_mode("tile") == "zoom"


@pytest.fixture
def environment(monkeypatch):
    def configure(installed, current, layer_shell=True):
        monkeypatch.setattr(base.shutil, "which", lambda c: c if c in installed else None)
        monkeypatch.setattr(session, "current", lambda: current)
        monkeypatch.setattr(session, "has_layer_shell", lambda: layer_shell)
        return {b.id: b.unavailable_reason() for b in BACKENDS}

    return configure


def test_detection(environment):
    everything = {"xwallpaper", "swaybg", "awww", "awww-daemon"}
    assert environment(everything, session.X11) == {
        "xwallpaper": None,
        "swaybg": "requires Wayland",
        "awww": "requires Wayland",
    }
    assert environment(everything, session.WAYLAND) == {
        "xwallpaper": "requires X11",
        "swaybg": None,
        "awww": None,
    }
    assert environment({"awww"}, session.WAYLAND)["awww"] == "not installed"
    assert (
        environment(everything, session.WAYLAND, layer_shell=False)["swaybg"]
        == "compositor lacks wlr-layer-shell"
    )


def test_run_reports_errors(monkeypatch):
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "bad image\n")
    )
    with pytest.raises(BackendError, match=r"^bad image$"):
        base.run(["xwallpaper"])


def test_helpers_are_recorded_and_terminated(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    helper = procs.Helper(["sleep", "60"])
    assert not helper.exited()
    procs.remember("sleep", helper.pid)
    assert procs.recorded_pid("sleep") == helper.pid
    procs.terminate(helper.pid, "not-sleep")  # another program under that PID
    assert not helper.exited()
    procs.terminate(helper.pid, "sleep")
    assert procs.recorded_pid("sleep") is None


def test_reused_pid_is_not_ours(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    helper = procs.Helper(["sleep", "60"])
    procs.remember("sleep", helper.pid)
    real = procs._start_time
    monkeypatch.setattr(procs, "_start_time", lambda *a: real(*a) + 1)
    assert procs.recorded_pid("sleep") is None
    monkeypatch.undo()
    procs.terminate(helper.pid, "sleep")
