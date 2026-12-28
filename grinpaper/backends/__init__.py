"""Wallpaper backends. To add one: write a module and list it in BACKENDS."""

from .awww import Awww
from .base import MODES, Backend, BackendError, Wallpaper
from .swaybg import Swaybg
from .xwallpaper import Xwallpaper

BACKENDS = (Xwallpaper(), Swaybg(), Awww())

__all__ = ["BACKENDS", "MODES", "Backend", "BackendError", "Wallpaper"]
