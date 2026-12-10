#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
version=$(node -p 'require("./package.json").version')
stage=dist/chromebook
install -d "$stage/DEBIAN" "$stage/opt/projet-plus" "$stage/usr/local/bin" \
  "$stage/usr/share/applications" "$stage/usr/share/icons/hicolor/512x512/apps"
cp -a dist/linux-unpacked "$stage/opt/projet-plus/x64"
cp -a dist/linux-arm64-unpacked "$stage/opt/projet-plus/arm64"
chmod 4755 "$stage/opt/projet-plus/"{x64,arm64}/chrome-sandbox
install -m 644 build/icon.png "$stage/usr/share/icons/hicolor/512x512/apps/projet-plus.png"

cat > "$stage/usr/local/bin/projet-plus" <<'EOF'
#!/bin/sh
case "$(uname -m)" in
  x86_64) arch=x64 ;;
  aarch64) arch=arm64 ;;
  *) printf 'Projet Plus exige un Chromebook 64 bits.\n' >&2; exit 1 ;;
esac
exec "/opt/projet-plus/$arch/projet-plus" "$@"
EOF
chmod 755 "$stage/usr/local/bin/projet-plus"

cat > "$stage/usr/share/applications/projet-plus.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Projet Plus
Comment=Organiser ses projets et suivre ses tâches
Exec=/usr/local/bin/projet-plus
Icon=projet-plus
Categories=Office;ProjectManagement;
Terminal=false
StartupWMClass=projet-plus
EOF

cat > "$stage/DEBIAN/control" <<EOF
Package: projet-plus
Version: $version
Architecture: all
Section: office
Priority: optional
Maintainer: PGI Plus
Depends: libc6 (>= 2.31), libasound2 | libasound2t64, libatk1.0-0 | libatk1.0-0t64, libatk-bridge2.0-0 | libatk-bridge2.0-0t64, libcups2 | libcups2t64, libdbus-1-3, libdrm2, libgbm1, libglib2.0-0 | libglib2.0-0t64, libgtk-3-0 | libgtk-3-0t64, libnspr4, libnss3, libx11-6, libxcomposite1, libxdamage1, libxext6, libxfixes3, libxkbcommon0, libxrandr2, libxcb1, libpango-1.0-0, libcairo2
Description: Gestion de projet locale avec Projet Plus
 Application de bureau pour Chromebook 64 bits (Intel, AMD et ARM).
EOF

output=dist/ProjetPlus-Chromebook-Autonome.deb
dpkg-deb --root-owner-group -Zxz -z6 --build "$stage" "$output"
dpkg-deb --info "$output"
file "$stage/opt/projet-plus/"{x64,arm64}/projet-plus
