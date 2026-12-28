import pytest

from grinpaper import monitors, session
from grinpaper.backends import Backend, BackendError, Wallpaper
from grinpaper.config import Config
from grinpaper.manager import Manager
from grinpaper.monitors import Monitor


class Fake(Backend):
    def __init__(self, name, modes=("zoom", "tile")):
        self.id = name
        self.modes = dict.fromkeys(modes, "")
        self.reason = self.error = self.note = None
        self.applied = []
        self.stopped = 0

    def unavailable_reason(self):
        return self.reason

    def apply(self, wallpapers):
        if self.error:
            raise BackendError(self.error)
        self.applied.append(wallpapers)

    def stop(self):
        self.stopped += 1
        return self.note


@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(session, "current", lambda: session.WAYLAND)
    monkeypatch.setattr(monitors, "get_monitors", lambda: [Monitor("DP-1", "1x1")])
    image = tmp_path / "a.png"
    image.touch()
    config = Config()
    config.set_monitor("DP-1", str(image), "tile")
    config.set_monitor("unplugged", str(image), "tile")
    config.save()
    return config, Fake("one"), Fake("two", modes=("zoom",)), str(image)


def test_switch_applies_then_stops_previous_and_is_saved(setup):
    config, one, two, image = setup
    two_notes = Manager(config, (one, two))
    notes = two_notes.switch("two")
    assert two.applied == [[Wallpaper("DP-1", image, "zoom")]]
    assert "does not support “tile”" in notes[0]
    assert one.stopped == 1 and two.stopped == 0
    assert Manager(Config(), (one, two)).current is two


def test_failed_switch_keeps_previous(setup):
    config, one, two, _ = setup
    two.error = "boom"
    manager = Manager(config, (one, two))
    with pytest.raises(BackendError, match="boom"):
        manager.switch("two")
    assert manager.current is one
    assert one.stopped == 0 and two.stopped == 1
    assert Config().backend(session.WAYLAND) is None


def test_switch_to_program_removed_meanwhile(setup):
    config, one, two, _ = setup
    manager = Manager(config, (one, two))
    two.reason = "not installed"
    with pytest.raises(BackendError, match="not installed"):
        manager.switch("two")
    assert manager.current is one


def test_choice_is_kept_per_session(setup, monkeypatch):
    config, one, two, _ = setup
    Manager(config, (one, two)).switch("two")
    monkeypatch.setattr(session, "current", lambda: session.X11)
    assert Manager(Config(), (one, two)).current is one


def test_saved_backend_gone_falls_back_with_a_note(setup):
    config, one, two, _ = setup
    config.set_backend(session.WAYLAND, "two")
    two.reason = "not installed"
    manager = Manager(config, (one, two))
    assert manager.current is one
    assert manager.initial_note == "two is unavailable (not installed). Using one instead."


def test_nothing_available(setup):
    config, one, two, _ = setup
    one.reason, two.reason = "requires X11", "not installed"
    manager = Manager(config, (one, two))
    assert manager.current is None
    assert manager.unavailable_summary() == "one: requires X11\ntwo: not installed"


def test_missing_image_is_reported(setup):
    config, one, two, _ = setup
    with pytest.raises(BackendError, match="File not found"):
        Manager(config, (one, two)).apply([Wallpaper("DP-1", "/nope.png", "zoom")])
    assert one.applied == []


def test_damaged_config(setup):
    config = setup[0]
    config.path.write_text("{broken")
    assert Config().monitor("DP-1") == ("", "zoom")
