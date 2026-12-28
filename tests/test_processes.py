"""Runs the Wayland backends against stand-in programs placed on PATH."""

import socket
import struct
import threading

import pytest

from grinpaper import app, procs, session
from grinpaper.backends import BackendError, Wallpaper, swaybg
from grinpaper.backends.awww import Awww
from grinpaper.backends.swaybg import Swaybg

WALLPAPERS = [Wallpaper("DP-1", "/a.png", "zoom")]


@pytest.fixture
def program(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    monkeypatch.setattr(swaybg, "SETTLE_TIME", 0.3)
    monkeypatch.setattr(Awww, "unavailable_reason", lambda self: None)

    def create(name, script):
        path = tmp_path / name
        path.write_text(f"#!/bin/sh\ncd '{tmp_path}'\n{script}\n")
        path.chmod(0o755)

    yield create
    for name in ("swaybg", "awww-daemon"):
        if pid := procs.recorded_pid(name):
            procs.terminate(pid, name)


def test_swaybg_replaces_its_previous_process(program):
    program("swaybg", "while :; do sleep 0.1; done")
    Swaybg().apply(WALLPAPERS)
    first = procs.recorded_pid("swaybg")
    Swaybg().apply(WALLPAPERS)
    second = procs.recorded_pid("swaybg")
    assert first and second and first != second
    assert procs._start_time(first, "swaybg") is None
    Swaybg().apply([])
    assert procs.recorded_pid("swaybg") is None


def test_swaybg_failure_keeps_the_previous_process(program):
    program("swaybg", "while :; do sleep 0.1; done")
    Swaybg().apply(WALLPAPERS)
    first = procs.recorded_pid("swaybg")
    program(
        "swaybg",
        "echo '2026-01-01 00:00:00 - [main.c:1] Failed to load image: /a.png' >&2\n"
        "while :; do sleep 0.1; done",
    )
    with pytest.raises(BackendError, match=r"^Failed to load image: /a\.png$"):
        Swaybg().apply(WALLPAPERS)
    assert procs.recorded_pid("swaybg") == first


def test_awww_starts_and_stops_its_own_daemon(program, tmp_path):
    program("awww-daemon", "touch ready; while :; do sleep 0.1; done")
    program("awww", '[ -e ready ] && echo "$@" >> calls')
    Awww().apply(WALLPAPERS)
    assert "img -o DP-1 --resize crop /a.png" in (tmp_path / "calls").read_text()
    assert Awww().stop() is None
    assert procs.recorded_pid("awww-daemon") is None


def test_awww_leaves_a_foreign_daemon_running(program):
    program("awww", "exit 0")
    Awww().apply(WALLPAPERS)
    assert procs.recorded_pid("awww-daemon") is None
    assert "not started by grinpaper" in Awww().stop()


def test_awww_reports_a_daemon_that_dies(program):
    program("awww", "exit 1")
    program("awww-daemon", "echo 'no layer shell' >&2; exit 1")
    with pytest.raises(BackendError, match="no layer shell"):
        Awww().apply(WALLPAPERS)


def test_reads_protocols_offered_by_the_compositor(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-test")
    assert not session.has_layer_shell()  # nobody listens there

    def event(obj, opcode, body):
        return struct.pack("=II", obj, (len(body) + 8) << 16 | opcode) + body

    name = session.LAYER_SHELL.encode() + b"\0"
    padded = name + b"\0" * (-len(name) % 4)
    reply = event(2, 0, struct.pack("=II", 1, len(name)) + padded + struct.pack("=I", 4))
    reply += event(3, 0, struct.pack("=I", 0))

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind(str(tmp_path / "wayland-test"))
        server.listen()

        def serve():
            connection, _ = server.accept()
            with connection:
                connection.recv(64)
                connection.sendall(reply)

        thread = threading.Thread(target=serve)
        thread.start()
        assert session.wayland_globals() == {session.LAYER_SHELL}
        thread.join()


def test_exits_with_an_error_when_nothing_is_available(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(app.Gtk, "init_check", lambda: (True, []))
    monkeypatch.setattr(session, "current", lambda: None)
    monkeypatch.setattr(app.sys, "argv", ["grinpaper", "--startup"])
    sent = []
    monkeypatch.setattr(app, "_notify", lambda title, body: sent.append(body))
    assert app.main() == 1
    assert "swaybg: " in sent[0]
