#!/usr/bin/env bash
set -euo pipefail

arch="${1:?Architecture manquante}"
[[ "$arch" == "$(dpkg --print-architecture)" ]]
root="publication/compta-plus-$arch"
mkdir -p "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/applications" "$root/usr/share/icons/hicolor/512x512/apps"
install -m 755 target/release/comptaplus "$root/usr/bin/compta-plus"
install -m 644 compta-plus/web/icons/icon-512.png "$root/usr/share/icons/hicolor/512x512/apps/compta-plus.png"
cat > "$root/DEBIAN/control" <<CONTROL
Package: compta-plus
Version: 1.0.0
Architecture: $arch
Maintainer: PGI Plus
Section: office
Priority: optional
Depends: libc6 (>= 2.35), libgcc-s1, libegl1, libgl1, libxkbcommon0, libxkbcommon-x11-0, libwayland-client0, libx11-6, libxcursor1, libxi6, libxrandr2, curl, xdg-utils
Description: Compta Plus
 Application de comptabilité générale, analytique, TVA et clôture.
CONTROL
cat > "$root/usr/share/applications/compta-plus.desktop" <<DESKTOP
[Desktop Entry]
Name=Compta Plus
Comment=Comptabilité générale et analytique
Exec=compta-plus
Icon=compta-plus
Type=Application
Terminal=false
Categories=Office;
DESKTOP
dpkg-deb --root-owner-group --build "$root" "publication/ComptaPlus-Chromebook-$arch.deb"
dpkg-deb -f "publication/ComptaPlus-Chromebook-$arch.deb" Package Version Architecture
