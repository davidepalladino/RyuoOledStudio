#!/bin/sh
# Install or update ryuo-oled-studio in /opt. Set DESTDIR to stage the files elsewhere.
set -eu

DESTDIR=${DESTDIR:-}
if [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then
    echo "Run as root: sudo ./install.sh" >&2
    exit 1
fi

SOURCE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
APP=/opt/ryuo-oled-studio
UNIT=ryuo-oled-user.service
ICONS=/usr/local/share/icons/hicolor

install -d -m 0755 "$DESTDIR$APP" "$DESTDIR/etc/systemd/user" "$DESTDIR/etc/udev/rules.d" \
    "$DESTDIR/usr/local/share/applications" "$DESTDIR/usr/local/bin" \
    "$DESTDIR$ICONS/scalable/apps"
install -m 0755 "$SOURCE/gui.py" "$SOURCE/daemon.py" "$DESTDIR$APP/"
install -m 0644 "$SOURCE/config.py" "$SOURCE/sensors.py" "$SOURCE/ryuo_oled.py" \
    "$SOURCE/LICENSE" "$DESTDIR$APP/"
install -m 0644 "$SOURCE/systemd/$UNIT" "$DESTDIR/etc/systemd/user/$UNIT"
install -m 0644 "$SOURCE/io.github.ryuo_oled.Gui.desktop" "$DESTDIR/usr/local/share/applications/"
install -m 0644 "$SOURCE/icons/io.github.ryuo_oled.Gui.svg" "$DESTDIR$ICONS/scalable/apps/"
touch "$DESTDIR$ICONS"  # Makes desktops notice the new icon.
install -m 0644 "$SOURCE/udev/70-ryuo-oled.rules" "$DESTDIR/etc/udev/rules.d/"
ln -sfn "$APP/gui.py" "$DESTDIR/usr/local/bin/ryuo-oled-studio"

# Apply the access rule to a cooler that is already connected.
if [ -z "$DESTDIR" ]; then
    udevadm control --reload
    udevadm trigger --action=change --subsystem-match=hidraw --settle
fi

# Load the new version in the session of the user who ran sudo, if the service is running.
if [ -z "$DESTDIR" ] && [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != root ]; then
    { systemctl --user --machine="$SUDO_USER@" daemon-reload &&
      systemctl --user --machine="$SUDO_USER@" try-restart "$UNIT"; } ||
        echo "Log out and back in to load the new version." >&2
fi

echo "Installed in $APP. Open 'Ryuo OLED Studio' from the application menu."
