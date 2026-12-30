#!/bin/sh
# Builds packages into dist/: ./packaging/build.sh [deb|fedora|opensuse|arch]...
# Without arguments all of them are built. No root or target distribution needed.
set -eu
umask 022

NFPM_VERSION="2.49.2"
NFPM_SHA256="494554fc9105c0bcea5c5e8e6cb9b4ac155ff5b22f27501c9e9e8d8803ca1c15"

NAME="grinpaper"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$ROOT/build"
DIST="$ROOT/dist"
cd "$ROOT"

VERSION="$(python3 -B -c 'from grinpaper import info; print(info.VERSION)')"
CHANGELOG_VERSION="$(sed -n '1s/^[^(]*(\([^)]*\)).*/\1/p' packaging/changelog)"
if [ "$CHANGELOG_VERSION" != "$VERSION" ]; then
    echo "error: packaging/changelog starts with '$CHANGELOG_VERSION', expected '$VERSION' - add an entry for this version" >&2
    exit 1
fi

# Uses nfpm from PATH, otherwise downloads a pinned release into build/
find_nfpm() {
    if command -v nfpm; then return; fi
    dir="$BUILD/nfpm-$NFPM_VERSION"
    if [ ! -x "$dir/nfpm" ]; then
        if [ "$(uname -m)" != x86_64 ]; then
            echo "error: install nfpm first: https://nfpm.goreleaser.com" >&2
            return 1
        fi
        mkdir -p "$dir"
        curl -fsSL -o "$dir/nfpm.tar.gz" \
            "https://github.com/goreleaser/nfpm/releases/download/v$NFPM_VERSION/nfpm_${NFPM_VERSION}_Linux_x86_64.tar.gz"
        echo "$NFPM_SHA256  $dir/nfpm.tar.gz" | sha256sum -c --quiet >&2
        tar -xzf "$dir/nfpm.tar.gz" -C "$dir" nfpm
    fi
    echo "$dir/nfpm"
}

# Prints a YAML list, one item per argument
list() {
    for item in "$@"; do printf '  - "%s"\n' "$item"; done
}

# Lays out the files exactly as they will be installed
stage() {
    app="$1/usr/share/$NAME"
    icons="$1/usr/share/icons/hicolor"
    rm -rf "$1"

    # Only .py files and assets, without __pycache__ and other local leftovers
    find "$NAME" -name '*.py' -o -path "$NAME/assets/*" -type f | while read -r file; do
        install -D -m 644 "$file" "$app/$file"
    done
    install -m 755 main.py "$app/main.py"
    install -m 644 LICENSE "$app/LICENSE"

    mkdir -p "$1/usr/bin"
    cat > "$1/usr/bin/$NAME" <<LAUNCHER
#!/bin/sh
exec /usr/bin/python3 /usr/share/$NAME/main.py "\$@"
LAUNCHER
    chmod 755 "$1/usr/bin/$NAME"
    install -D -m 644 "packaging/$NAME.desktop" "$1/usr/share/applications/$NAME.desktop"
    install -D -m 644 "$NAME/assets/$NAME.svg" "$icons/scalable/apps/$NAME.svg"
    install -D -m 644 "$NAME/assets/$NAME.png" "$icons/256x256/apps/$NAME.png"
    if [ "$2" = deb ]; then
        install -D -m 644 LICENSE "$1/usr/share/doc/$NAME/copyright"
        gzip -9n -c packaging/changelog > "$1/usr/share/doc/$NAME/changelog.gz"
    else
        install -D -m 644 LICENSE "$1/usr/share/licenses/$NAME/LICENSE"
    fi
}

build() {
    # Dependency names differ between distributions, everything else is shared
    release=1
    case "$1" in
        deb)
            packager=deb; release=""; file="${NAME}_${VERSION}_all.deb"
            depends="$(list 'python3 (>= 3.10)' python3-gi gir1.2-gtk-3.0 gir1.2-gdkpixbuf-2.0 \
                librsvg2-common x11-xserver-utils)"
            recommends="$(list 'xwallpaper | swaybg' gir1.2-ayatanaappindicator3-0.1)" ;;
        fedora)
            packager=rpm; file="$NAME-$VERSION-1.fedora.noarch.rpm"
            depends="$(list 'python3 >= 3.10' python3-gobject gtk3 gdk-pixbuf2 xrandr)"
            recommends="$(list swaybg libayatana-appindicator-gtk3)" ;;
        opensuse)
            packager=rpm; file="$NAME-$VERSION-1.opensuse.noarch.rpm"
            depends="$(list 'python3 >= 3.10' python3-gobject python3-gobject-Gdk \
                typelib-1_0-Gtk-3_0 typelib-1_0-GdkPixbuf-2_0 xrandr)"
            recommends="$(list xwallpaper swaybg typelib-1_0-AyatanaAppIndicator3-0_1)" ;;
        arch)
            packager=archlinux; file="$NAME-$VERSION-1-any.pkg.tar.zst"
            depends="$(list 'python>=3.10' python-gobject gtk3 gdk-pixbuf2 xorg-xrandr \
                libayatana-appindicator)"
            recommends="" ;;
        *) echo "error: unknown target '$1', use deb, fedora, opensuse or arch" >&2; exit 1 ;;
    esac

    stage "$BUILD/$1" "$1"
    cat > "$BUILD/$1.yaml" <<CONFIG
name: $NAME
arch: all
platform: linux
version: "$VERSION"
release: "$release"
section: graphics
priority: optional
maintainer: Paweł Jelonek <dev@jazzcat.pl>
homepage: https://github.com/paweljelonek/grinpaper
license: MIT
description: |-
  Per-monitor wallpaper manager for X11 and Wayland
  GTK3 interface that sets a different wallpaper on each monitor using
  xwallpaper, swaybg or awww, with a system tray icon, autostart and
  persistent settings. At least one of these programs is needed.
depends:
$depends
recommends:
$recommends
contents:
  - src: $BUILD/$1/
    dst: /
    type: tree
deb:
  compression: xz
archlinux:
  packager: Paweł Jelonek <dev@jazzcat.pl>
CONFIG
    "$NFPM" package --config "$BUILD/$1.yaml" --packager "$packager" --target "$DIST/$file"
    (cd "$DIST" && sha256sum "$file" > "$file.sha256")
}

[ $# -gt 0 ] || set -- deb fedora opensuse arch
mkdir -p "$BUILD" "$DIST"
NFPM="$(find_nfpm)"
for target in "$@"; do build "$target"; done
