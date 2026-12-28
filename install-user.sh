#!/bin/sh
# Install the menu entry and the user service. No root; nothing is started.
set -eu

if [ "$(id -u)" -eq 0 ]; then
    echo "Run this as your normal user, without sudo." >&2
    exit 1
fi

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
case $DIR in
    *[!A-Za-z0-9/._\ -]*) echo "Unsupported characters in path: $DIR" >&2; exit 1 ;;
esac
UNITS=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
APPS=${XDG_DATA_HOME:-$HOME/.local/share}/applications

mkdir -p "$UNITS" "$APPS"
sed "s|@DIR@|$DIR|" "$DIR/systemd/ryuo-oled-user.service" > "$UNITS/ryuo-oled-user.service"
sed "s|@DIR@|$DIR|" "$DIR/io.github.ryuo_oled.Gui.desktop" > "$APPS/io.github.ryuo_oled.Gui.desktop"
systemctl --user daemon-reload
echo "Installed. Open 'Ryuo OLED' from the application menu, or run: python3 $DIR/gui.py"
