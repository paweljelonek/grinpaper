#!/bin/sh
# Builds an architecture-independent .deb package into dist/
set -eu
umask 022

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME="grinpaper"
VERSION="$(cd "$ROOT" && python3 -B -c 'from grinpaper import info; print(info.VERSION)')"
MAINTAINER="Paweł Jelonek <dev@jazzcat.pl>"

case "$VERSION" in
    [0-9]*) ;;
    *) echo "error: VERSION in grinpaper/info.py must start with a digit, got '$VERSION'" >&2; exit 1 ;;
esac

CHANGELOG_VERSION="$(sed -n '1s/^[^(]*(\([^)]*\)).*/\1/p' "$ROOT/packaging/changelog")"
if [ "$CHANGELOG_VERSION" != "$VERSION" ]; then
    echo "error: packaging/changelog starts with '$CHANGELOG_VERSION', expected '$VERSION' - add an entry for this version" >&2
    exit 1
fi

PKG="$ROOT/build/${NAME}_${VERSION}_all"
APP="$PKG/usr/share/$NAME"

rm -rf "$PKG"
ICONS="$PKG/usr/share/icons/hicolor"
mkdir -p "$PKG/DEBIAN" "$APP/$NAME/backends" "$APP/$NAME/gui" "$APP/$NAME/assets" "$PKG/usr/bin" \
         "$PKG/usr/share/applications" "$PKG/usr/share/doc/$NAME" \
         "$ICONS/scalable/apps" "$ICONS/256x256/apps"

# Application code (without __pycache__ and other local leftovers)
install -m 755 "$ROOT/main.py" "$APP/main.py"
install -m 644 "$ROOT/$NAME"/*.py "$APP/$NAME/"
install -m 644 "$ROOT/$NAME"/backends/*.py "$APP/$NAME/backends/"
install -m 644 "$ROOT/$NAME"/gui/*.py "$APP/$NAME/gui/"
install -m 644 "$ROOT/$NAME"/assets/* "$APP/$NAME/assets/"
install -m 644 "$ROOT/LICENSE" "$APP/LICENSE"

# Launcher, menu entry, icon, copyright
cat > "$PKG/usr/bin/$NAME" <<LAUNCHER
#!/bin/sh
exec /usr/bin/python3 /usr/share/$NAME/main.py "\$@"
LAUNCHER
chmod 755 "$PKG/usr/bin/$NAME"
install -m 644 "$ROOT/packaging/$NAME.desktop" "$PKG/usr/share/applications/$NAME.desktop"
install -m 644 "$ROOT/$NAME/assets/$NAME.svg" "$ICONS/scalable/apps/$NAME.svg"
install -m 644 "$ROOT/$NAME/assets/$NAME.png" "$ICONS/256x256/apps/$NAME.png"
install -m 644 "$ROOT/LICENSE" "$PKG/usr/share/doc/$NAME/copyright"
gzip -9n -c "$ROOT/packaging/changelog" > "$PKG/usr/share/doc/$NAME/changelog.gz"
chmod 644 "$PKG/usr/share/doc/$NAME/changelog.gz"

cat > "$PKG/DEBIAN/control" <<CONTROL
Package: $NAME
Version: $VERSION
Section: graphics
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, gir1.2-gdkpixbuf-2.0, librsvg2-common, x11-xserver-utils
Recommends: xwallpaper | swaybg, gir1.2-ayatanaappindicator3-0.1
Installed-Size: $(du -sk "$PKG/usr" | cut -f1)
Maintainer: $MAINTAINER
Homepage: https://github.com/paweljelonek/grinpaper
Description: per-monitor wallpaper manager for X11 and Wayland
 GTK3 interface that sets a different wallpaper on each monitor using
 xwallpaper, swaybg or awww, with a system tray icon, autostart and
 persistent settings. At least one of these programs is needed.
CONTROL

mkdir -p "$ROOT/dist"
# xz instead of the zstd default on newer Ubuntu/Mint - readable by every dpkg version
dpkg-deb -Zxz --build --root-owner-group "$PKG" "$ROOT/dist/${NAME}_${VERSION}_all.deb"
(cd "$ROOT/dist" && sha256sum "${NAME}_${VERSION}_all.deb" > "${NAME}_${VERSION}_all.deb.sha256")
echo "Built: dist/${NAME}_${VERSION}_all.deb"
