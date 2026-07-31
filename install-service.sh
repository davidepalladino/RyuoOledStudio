#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    echo "Run this installer as root: sudo ./install-service.sh" >&2
    exit 1
fi

SOURCE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
INSTALL_DIR=/usr/local/lib/ryuo-oled-linux

install -d -m 0755 "$INSTALL_DIR"
install -m 0644 "$SOURCE_DIR/ryuo_oled.py" "$INSTALL_DIR/ryuo_oled.py"
install -m 0755 "$SOURCE_DIR/dashboard.py" "$INSTALL_DIR/dashboard.py"
install -m 0644 "$SOURCE_DIR/systemd/ryuo-oled.service" /etc/systemd/system/ryuo-oled.service

if [ ! -e /etc/default/ryuo-oled ]; then
    install -m 0644 /dev/null /etc/default/ryuo-oled
    printf '%s\n' 'RYUO_OPTIONS="--page-seconds 5 --sample-seconds 1 --gpu-max-rpm 4500"' \
        > /etc/default/ryuo-oled
fi

systemctl daemon-reload
echo "Installed ryuo-oled.service. Review /etc/default/ryuo-oled, then run:"
echo "  systemctl enable --now ryuo-oled.service"
