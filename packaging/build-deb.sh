#!/bin/sh
# Build the Debian package: build-deb.sh VERSION OUTPUT_DIRECTORY
set -eu

VERSION=${1:?missing version}
OUTPUT=${2:?missing output directory}
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(mktemp -d)
trap 'rm -rf "$ROOT"' EXIT
chmod 0755 "$ROOT"

"$HERE/stage.sh" "$ROOT"
install -d -m 0755 "$ROOT/DEBIAN" "$ROOT/usr/share/doc/ryuo-oled-studio"
install -m 0644 "$HERE/../LICENSE" "$ROOT/usr/share/doc/ryuo-oled-studio/copyright"
cat > "$ROOT/DEBIAN/control" <<EOF
Package: ryuo-oled-studio
Version: $VERSION
Architecture: all
Maintainer: davidepalladino <davidepalladino@users.noreply.github.com>
Section: utils
Priority: optional
Homepage: https://github.com/davidepalladino/RyuoOledStudio
Depends: python3 (>= 3.11), python3-gi, python3-gi-cairo, gir1.2-gtk-4.0 (>= 4.12), hicolor-icon-theme, udev, libpam-systemd, pkexec
Description: Sensor pages for the OLED of the first-generation ASUS ROG Ryuo
 Graphical editor and user service that show temperatures and other sensor
 values on the cooler's display. Unofficial, not affiliated with ASUS.
EOF
cat > "$ROOT/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
# Apply the access rule to a cooler that is already connected.
if [ "$1" = configure ] && [ -d /run/udev ]; then
    udevadm control --reload || true
    udevadm trigger --action=change --subsystem-match=hidraw || true
fi
EOF
chmod 0755 "$ROOT/DEBIAN/postinst"

mkdir -p "$OUTPUT"
dpkg-deb --root-owner-group --build "$ROOT" "$OUTPUT/ryuo-oled-studio_${VERSION}_all.deb"
