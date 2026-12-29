#!/bin/sh
# Remove what install.sh installed. Saved pages in ~/.config/ryuo-oled are kept.
set -eu

DESTDIR=${DESTDIR:-}
if [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then
    echo "Run as root: sudo ./uninstall.sh" >&2
    exit 1
fi

UNIT=ryuo-oled-user.service

if [ -z "$DESTDIR" ] && [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != root ]; then
    systemctl --user --machine="$SUDO_USER@" disable --now "$UNIT" ||
        echo "Could not stop the service for $SUDO_USER; it ends at logout." >&2
fi

rm -f "$DESTDIR/usr/local/bin/ryuo-oled-studio" "$DESTDIR/etc/systemd/user/$UNIT" \
    "$DESTDIR/etc/udev/rules.d/70-ryuo-oled.rules" \
    "$DESTDIR/usr/local/share/applications/io.github.ryuo_oled.Gui.desktop" \
    "$DESTDIR/usr/local/share/icons/hicolor/scalable/apps/io.github.ryuo_oled.Gui.svg"
rm -rf "$DESTDIR/opt/ryuo-oled-studio"

[ -n "$DESTDIR" ] || udevadm control --reload

echo "Removed. Saved pages are still in ~/.config/ryuo-oled."
