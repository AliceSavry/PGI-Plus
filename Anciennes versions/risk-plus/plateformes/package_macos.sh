#!/usr/bin/env bash
set -euo pipefail

app='publication/disque/Risk Plus.app'
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
lipo -create target/{aarch64,x86_64}-apple-darwin/release/risk-plus -output "$app/Contents/MacOS/Risk Plus"
chmod 755 "$app/Contents/MacOS/Risk Plus"
lipo "$app/Contents/MacOS/Risk Plus" -verify_arch x86_64 arm64
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleExecutable</key><string>Risk Plus</string>
  <key>CFBundleIdentifier</key><string>fr.pgiplus.riskplus</string>
  <key>CFBundleDisplayName</key><string>Risk Plus</string>
  <key>CFBundleName</key><string>Risk Plus</string>
  <key>CFBundleIconFile</key><string>RiskPlus.icns</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>3.2.0</string>
  <key>CFBundleVersion</key><string>320</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
iconset='publication/RiskPlus.iconset'
mkdir -p "$iconset"
for size in 16 32 128 256 512; do
  sips -z "$size" "$size" risk-plus/native/assets/icon.png --out "$iconset/icon_${size}x${size}.png" >/dev/null
  sips -z "$((size*2))" "$((size*2))" risk-plus/native/assets/icon.png --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$iconset" -o "$app/Contents/Resources/RiskPlus.icns"
plutil -lint "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
ln -s /Applications publication/disque/Applications
hdiutil create -fs HFS+ -volname 'Risk Plus 3.2' -srcfolder publication/disque -format UDZO publication/RiskPlus-macOS.dmg
hdiutil verify publication/RiskPlus-macOS.dmg
