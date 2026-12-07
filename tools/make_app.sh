#!/bin/bash
# Builds "NVDA for Mac.app": a small app bundle that starts nvdamac with the Python it was
# installed into, so macOS asks for Accessibility and Input Monitoring for the app itself (not for
# Terminal), and it can be added to Login Items to start with the Mac.
#
#     python3 -m pip install -e . && tools/make_app.sh [dest dir, default: dist]
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
dest=${1:-$here/dist}
python=${PYTHON:-$(command -v python3)}
"$python" -c "import nvdamac" || { echo "install first: $python -m pip install -e ."; exit 1; }
"$python" -m nvdamac.speechplayer.build || echo "NV Speech Player not built (no C++ compiler); it builds on first use"
version=$("$python" -c "import nvdamac; print(nvdamac.__version__)")
app="$dest/NVDA for Mac.app"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cat > "$app/Contents/MacOS/nvdamac" <<EOF
#!/bin/bash
exec "$python" -m nvdamac "\$@" >> "\$HOME/Library/Logs/nvda-mac.log" 2>&1
EOF
chmod +x "$app/Contents/MacOS/nvdamac"
cat > "$app/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>NVDA for Mac</string>
  <key>CFBundleDisplayName</key><string>NVDA for Mac</string>
  <key>CFBundleIdentifier</key><string>org.nvdamac.screenreader</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleExecutable</key><string>nvdamac</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSUIElement</key><true/>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSAppleEventsUsageDescription</key><string>NVDA for Mac reads the apps you use.</string>
</dict>
</plist>
EOF
codesign --force --sign - "$app" 2>/dev/null || true
echo "built $app (log: ~/Library/Logs/nvda-mac.log)"
