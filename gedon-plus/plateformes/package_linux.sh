#!/usr/bin/env bash
set -euo pipefail

arch="${1:?Architecture manquante}"
[[ "$arch" == "$(dpkg --print-architecture)" ]]
root="publication/gedon-plus-$arch"
mkdir -p "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/applications" "$root/usr/share/icons/hicolor/512x512/apps"
install -m 755 target/release/gedon-plus "$root/usr/bin/gedon-plus"
install -m 644 gedon-plus/web/icons/icon-512.png "$root/usr/share/icons/hicolor/512x512/apps/gedon-plus.png"
cat > "$root/DEBIAN/control" <<CONTROL
Package: gedon-plus
Version: 1.10.0
Architecture: $arch
Maintainer: PGI Plus
Section: office
Priority: optional
Depends: libc6 (>= 2.35), libgcc-s1, libegl1, libgl1, libxkbcommon0, libxkbcommon-x11-0, libwayland-client0, libx11-6, libxcursor1, libxi6, libxrandr2, curl, xdg-utils
Description: GED&ON Plus
 Application de gestion et classement des documents.
CONTROL
cat > "$root/usr/share/applications/gedon-plus.desktop" <<DESKTOP
[Desktop Entry]
Name=GED&ON Plus
Comment=Gestion électronique des documents
Exec=gedon-plus
Icon=gedon-plus
Type=Application
Terminal=false
Categories=Office;
DESKTOP
dpkg-deb --root-owner-group --build "$root" "publication/GedonPlus-Chromebook-$arch.deb"
dpkg-deb -f "publication/GedonPlus-Chromebook-$arch.deb" Package Version Architecture
