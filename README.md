<p align="center"><img src="grinpaper/assets/grinpaper.svg" alt="grinpaper icon" width="128"></p>

# grinpaper

A small GTK3 app that sets a different wallpaper on each monitor, on X11 and Wayland. You choose which program draws the wallpaper and can change it while the app is running.

It builds on the idea of my earlier project, [xwallpaper-gui](https://github.com/paweljelonek/xwallpaper-gui), which works only with xwallpaper on X11.

## Features

- Per-monitor image, scaling mode and preview
- Detects which wallpaper programs are installed and work in your session
- Tray icon, autostart, wallpapers restored on login
- Optional check for new releases (the only network request it makes)

## Supported programs

| Program | Session | Scaling modes |
|---|---|---|
| [xwallpaper](https://github.com/stoeckmann/xwallpaper) | X11 | all |
| [swaybg](https://github.com/swaywm/swaybg) | Wayland | all |
| [awww](https://codeberg.org/LGFae/awww) (formerly swww) | Wayland | all except tile |

At least one is required, otherwise the app will not start. The Wayland programs need a compositor with `wlr-layer-shell`, such as Sway or Hyprland. GNOME does not have it.

Tested with xwallpaper 0.7.3 on X11, and with swaybg 1.2.0 and awww 0.12.1 on Sway 1.9.

## Install

Build and install the package on Debian, Ubuntu or Mint:

```bash
./packaging/build-deb.sh
sudo apt install ./dist/grinpaper_*_all.deb
```

Or run from source:

```bash
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1 x11-xserver-utils xwallpaper
./main.py
```

On Wayland install `swaybg` or `awww` instead of `xwallpaper`. `awww` may not be packaged for your distribution.

## Usage

Run `grinpaper`. Closing the window keeps it in the tray; launching it again brings the window back.

Sway and Hyprland do not run desktop autostart entries themselves. Start `grinpaper --startup` from the compositor's config instead.

Settings are stored in `~/.config/grinpaper/`.

## Development

```bash
/usr/bin/python3 -m venv --system-site-packages venv   # system Python is needed for PyGObject
venv/bin/pip install --upgrade pip && venv/bin/pip install --group dev
venv/bin/ruff check . && venv/bin/mypy
xvfb-run venv/bin/python -m pytest
```

To support another program, add a module in `grinpaper/backends/` and list it in `BACKENDS`.

## License

[MIT](LICENSE)
