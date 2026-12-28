#!/bin/sh
# Build the Arch package and its source archive: build-arch.sh VERSION OUTPUT_DIRECTORY
# Uses the committed files (HEAD). makepkg refuses to run as root.
set -eu

VERSION=${1:?missing version}
mkdir -p "${2:?missing output directory}"
OUTPUT=$(CDPATH= cd -- "$2" && pwd)
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
NAME=ryuo-oled-studio-$VERSION
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

git -C "$HERE/.." archive --format=tar.gz --prefix="$NAME/" -o "$WORK/$NAME.tar.gz" HEAD
sum=$(sha256sum "$WORK/$NAME.tar.gz" | cut -d ' ' -f 1)
cp "$HERE/arch/ryuo-oled-studio.install" "$WORK/"
sed -e "s/^pkgver=.*/pkgver=$VERSION/" -e "s/^sha256sums=.*/sha256sums=('$sum')/" \
    "$HERE/arch/PKGBUILD" > "$WORK/PKGBUILD"
# The archive is already here, so makepkg does not download it.
(cd "$WORK" && env -u SRCDEST -u BUILDDIR PKGDEST="$OUTPUT" PKGEXT=.pkg.tar.zst makepkg --force)
cp "$WORK/$NAME.tar.gz" "$OUTPUT/"
