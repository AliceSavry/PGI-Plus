#!/usr/bin/env bash
set -euo pipefail

arch="${1:?Architecture manquante}"
[[ "$arch" == "$(dpkg --print-architecture)" ]]
root="publication/risk-plus-$arch"
mkdir -p "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/applications" "$root/usr/share/icons/hicolor/512x512/apps"
install -m 755 target/release/risk-plus "$root/usr/bin/risk-plus"
install -m 644 risk-plus/web/icons/icon-512.png "$root/usr/share/icons/hicolor/512x512/apps/risk-plus.png"
cat > "$root/DEBIAN/control" <<CONTROL
Package: risk-plus
Version: 3.2.0
Architecture: $arch
Maintainer: PGI Plus
Section: office
Priority: optional
Depends: libc6 (>= 2.35), libgcc-s1, libegl1, libgl1, libxkbcommon0, libxkbcommon-x11-0, libwayland-client0, libx11-6, libxcursor1, libxi6, libxrandr2, curl, xdg-utils
Description: Risk Plus 3.2
 Application de diagnostic qualité, suivi des risques, Kanban et DUERP.
CONTROL
cat > "$root/usr/share/applications/risk-plus.desktop" <<DESKTOP
[Desktop Entry]
Name=Risk Plus
Comment=Diagnostic qualité et risques
Exec=risk-plus
Icon=risk-plus
Type=Application
Terminal=false
Categories=Office;
DESKTOP
dpkg-deb --root-owner-group --build "$root" "publication/RiskPlus-Chromebook-$arch.deb"
dpkg-deb -f "publication/RiskPlus-Chromebook-$arch.deb" Package Version Architecture
