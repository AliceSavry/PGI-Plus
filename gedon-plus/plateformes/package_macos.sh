#!/usr/bin/env bash
set -euo pipefail

app='publication/disque/GED&ON Plus.app'
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
lipo -create target/{aarch64,x86_64}-apple-darwin/release/gedon-plus -output "$app/Contents/MacOS/GED&ON Plus"
chmod 755 "$app/Contents/MacOS/GED&ON Plus"
lipo "$app/Contents/MacOS/GED&ON Plus" -verify_arch x86_64 arm64
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleExecutable</key><string>GED&amp;ON Plus</string>
  <key>CFBundleIdentifier</key><string>fr.pgiplus.gedonplus</string>
  <key>CFBundleDisplayName</key><string>GED&amp;ON Plus</string>
  <key>CFBundleName</key><string>GED&amp;ON Plus</string>
  <key>CFBundleIconFile</key><string>GedonPlus.icns</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.10.0</string>
  <key>CFBundleVersion</key><string>1100</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
iconset='publication/GedonPlus.iconset'
mkdir -p "$iconset"
for size in 16 32 128 256 512; do
  sips -z "$size" "$size" gedon-plus/native/assets/icon.png --out "$iconset/icon_${size}x${size}.png" >/dev/null
  sips -z "$((size*2))" "$((size*2))" gedon-plus/native/assets/icon.png --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$iconset" -o "$app/Contents/Resources/GedonPlus.icns"
plutil -lint "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
ln -s /Applications publication/disque/Applications
hdiutil create -fs HFS+ -volname 'GED&ON Plus' -srcfolder publication/disque -format UDZO publication/GedonPlus-macOS.dmg
hdiutil verify publication/GedonPlus-macOS.dmg
