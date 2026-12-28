import shlex

from grinpaper import autostart, updates


def test_versions():
    assert updates.is_newer("v0.2.0", "0.1.9")
    assert not updates.is_newer("1.0", "1.0.0")
    assert not updates.is_newer("nightly", "0.1.0")


def test_autostart(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    autostart.set_enabled(True)
    text = (tmp_path / "autostart" / "grinpaper.desktop").read_text()
    command = next(line[5:] for line in text.splitlines() if line.startswith("Exec="))
    assert shlex.split(command)[1:] == [str(autostart.info.PACKAGE_DIR.parent / "main.py"),
                                        "--startup"]
    autostart.set_enabled(False)
    assert not autostart.is_enabled()
