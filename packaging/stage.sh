#!/bin/sh
# Copy the program into a package tree, using the distribution paths under /usr.
set -eu

DEST=${1:?usage: stage.sh DESTINATION}
SOURCE=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
APP=/usr/share/ryuo-oled-studio
ICONS=/usr/share/icons/hicolor/scalable/apps

install -d -m 0755 "$DEST$APP" "$DEST/usr/bin" "$DEST/usr/lib/systemd/user" \
    "$DEST/usr/lib/udev/rules.d" "$DEST/usr/share/applications" \
    "$DEST$ICONS"
install -m 0755 "$SOURCE/gui.py" "$SOURCE/daemon.py" "$DEST$APP/"
install -m 0644 "$SOURCE/config.py" "$SOURCE/sensors.py" "$SOURCE/ryuo_oled.py" "$DEST$APP/"
install -m 0644 "$SOURCE/udev/70-ryuo-oled.rules" "$DEST/usr/lib/udev/rules.d/"
install -m 0644 "$SOURCE/icons/io.github.ryuo_oled.Gui.svg" "$DEST$ICONS/"
for file in systemd/ryuo-oled-user.service:usr/lib/systemd/user \
            io.github.ryuo_oled.Gui.desktop:usr/share/applications; do
    target=$DEST/${file#*:}/$(basename "${file%%:*}")
    sed "s|/opt/ryuo-oled-studio|$APP|g" "$SOURCE/${file%%:*}" > "$target"
    chmod 0644 "$target"
done
ln -sfn "$APP/gui.py" "$DEST/usr/bin/ryuo-oled-studio"
