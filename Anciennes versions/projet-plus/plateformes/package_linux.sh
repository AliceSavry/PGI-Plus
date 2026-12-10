#!/usr/bin/env bash
set -euo pipefail

arch="${1:?Architecture manquante}"
[[ "$arch" == "$(dpkg --print-architecture)" ]]
root="publication/projet-plus-$arch"
mkdir -p "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/applications" "$root/usr/share/icons/hicolor/512x512/apps"
install -m 755 target/release/projet_plus_liquid "$root/usr/bin/projet-plus"
install -m 644 projet-plus/tablette/icon-512.png "$root/usr/share/icons/hicolor/512x512/apps/projet-plus.png"
cat > "$root/DEBIAN/control" <<CONTROL
Package: projet-plus
Version: 1.9.0
Architecture: $arch
Maintainer: PGI Plus
Section: office
Priority: optional
Depends: libc6 (>= 2.35), libgcc-s1, libegl1, libgl1, libxkbcommon0, libxkbcommon-x11-0, libwayland-client0, libx11-6, libxcursor1, libxi6, libxrandr2, curl, xdg-utils, zenity
Description: Projet Plus 1.9.0
 Application de gestion de projet, planning Gantt, PDFCraft et facturation.
CONTROL
cat > "$root/usr/share/applications/projet-plus.desktop" <<DESKTOP
[Desktop Entry]
Name=Projet Plus
Comment=Gestion de projet
Exec=projet-plus
Icon=projet-plus
Type=Application
Terminal=false
Categories=Office;ProjectManagement;
DESKTOP
dpkg-deb --root-owner-group --build "$root" "publication/ProjetPlus-Chromebook-$arch.deb"
dpkg-deb -f "publication/ProjetPlus-Chromebook-$arch.deb" Package Version Architecture
