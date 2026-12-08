#!/usr/bin/env bash
set -euo pipefail

app='publication/disque/Projet Plus.app'
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
lipo -create target/{aarch64,x86_64}-apple-darwin/release/projet_plus_liquid -output "$app/Contents/MacOS/Projet Plus"
chmod 755 "$app/Contents/MacOS/Projet Plus"
lipo "$app/Contents/MacOS/Projet Plus" -verify_arch x86_64 arm64
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleExecutable</key><string>Projet Plus</string>
  <key>CFBundleIdentifier</key><string>fr.pgiplus.projetplus</string>
  <key>CFBundleDisplayName</key><string>Projet Plus</string>
  <key>CFBundleName</key><string>Projet Plus</string>
  <key>CFBundleIconFile</key><string>ProjetPlus.icns</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.9.0</string>
  <key>CFBundleVersion</key><string>190</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
iconset='publication/ProjetPlus.iconset'
mkdir -p "$iconset"
for size in 16 32 128 256 512; do
  sips -z "$size" "$size" projet-plus/build/icon.png --out "$iconset/icon_${size}x${size}.png" >/dev/null
  sips -z "$((size*2))" "$((size*2))" projet-plus/build/icon.png --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$iconset" -o "$app/Contents/Resources/ProjetPlus.icns"
plutil -lint "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
ln -s /Applications publication/disque/Applications
hdiutil create -fs HFS+ -volname 'Projet Plus 1.9.0' -srcfolder publication/disque -format UDZO publication/ProjetPlus-macOS.dmg
hdiutil verify publication/ProjetPlus-macOS.dmg
