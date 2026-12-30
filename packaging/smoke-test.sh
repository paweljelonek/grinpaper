#!/bin/sh
# Installs the package built for this distribution and checks that it runs.
# Changes the system, so use it in a throwaway container, as root:
#   docker run --rm -v "$PWD:/src:ro" fedora /src/packaging/smoke-test.sh
set -eu

DIST="$(cd "$(dirname "$0")/../dist" && pwd)"
. /etc/os-release
echo "== $PRETTY_NAME"
case "$ID ${ID_LIKE:-}" in
    *debian*)
        export DEBIAN_FRONTEND=noninteractive
        apt-get -qq update
        apt-get -qq install -y "$DIST"/grinpaper_*_all.deb xvfb >/dev/null ;;
    *suse*)  # the container image turns recommended packages off by default
        zypper -q -n --no-gpg-checks install --recommends --allow-unsigned-rpm \
            "$DIST"/grinpaper-*.opensuse.noarch.rpm xorg-x11-server-Xvfb >/dev/null ;;
    *fedora*)
        dnf -q -y install "$DIST"/grinpaper-*.fedora.noarch.rpm xorg-x11-server-Xvfb >/dev/null ;;
    *arch*)
        pacman -Syu --noconfirm xorg-server-xvfb >/dev/null
        pacman -U --noconfirm "$DIST"/grinpaper-*-any.pkg.tar.zst >/dev/null ;;
    *) echo "error: unsupported distribution $ID" >&2; exit 1 ;;
esac

WORK="$(mktemp -d)"
export XDG_CONFIG_HOME="$WORK/config" XDG_RUNTIME_DIR="$WORK/run" DISPLAY=:99
mkdir -p "$XDG_RUNTIME_DIR" "$XDG_CONFIG_HOME/grinpaper" "$WORK/bin"
Xvfb :99 -screen 0 1280x720x24 >"$WORK/xvfb.log" 2>&1 &
sleep 2

# A stand-in records the calls, as not every distribution packages xwallpaper
cat > "$WORK/bin/xwallpaper" <<STUB
#!/bin/sh
echo "\$@" >> "$WORK/calls"
STUB
chmod +x "$WORK/bin/xwallpaper"
export PATH="$WORK/bin:$PATH"

monitor="$(xrandr | sed -n 's/ connected.*//p')"
image=/usr/share/icons/hicolor/256x256/apps/grinpaper.png
cat > "$XDG_CONFIG_HOME/grinpaper/config.json" <<CONFIG
{"monitors": {"$monitor": {"image_path": "$image", "mode": "max"}}, "check_updates": false}
CONFIG

grinpaper --startup >"$WORK/log" 2>&1 &
app=$!
sleep 8
status=0
kill "$app" || status=1
wait "$app" || status=1
cat "$WORK/log"
grep -qx -- "--output $monitor --maximize $image" "$WORK/calls" || status=1
if grep -E 'Traceback|AyatanaAppIndicator3 not found|Cannot load' "$WORK/log"; then status=1; fi
[ "$status" = 0 ] && echo "OK" || echo "FAILED"
exit "$status"
