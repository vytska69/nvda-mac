#!/bin/bash
# Builds the installers: "NVDA for Mac.app" with Python, PyObjC, eSpeak NG (and its voices),
# liblouis (and its braille tables) and NV Speech Player inside, packed as a .dmg (drag to
# Applications) and a .pkg (installs to /Applications).
#
#     brew install espeak-ng liblouis && python3 -m pip install . pyinstaller && tools/build_installer.sh
#
# Output: dist/NVDA-for-Mac-<version>-<arch>.dmg and .pkg
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
cd "$here"
python=${PYTHON:-python3}
arch=$(uname -m)
version=$("$python" -c "import nvdamac; print(nvdamac.__version__)")
name="NVDA for Mac"
stage="$here/build/stage"
rm -rf build dist
mkdir -p "$stage/louis/liblouis"

# Native parts: NV Speech Player (built here), eSpeak NG and liblouis (from Homebrew) with their data.
"$python" -c "import pathlib, sys; from nvdamac.speechplayer.build import build; print(build(pathlib.Path(sys.argv[1]).resolve()))" "$stage/libspeechPlayer.dylib"
espeak=$(brew --prefix espeak-ng)
louis=$(brew --prefix liblouis)
cp -L "$espeak/lib/libespeak-ng.dylib" "$stage/libespeak-ng.dylib"
cp -L "$louis/lib/liblouis.dylib" "$stage/liblouis.dylib"
data_dir=$(ls -d "$espeak"/share/espeak-ng-data 2>/dev/null || ls -d "$espeak"/lib/espeak-ng-data)
cp -R "$louis/share/liblouis/tables" "$stage/louis/liblouis/tables"

cat > build/launcher.py <<'EOF'
import sys
from nvdamac.__main__ import main
sys.exit(main())
EOF

"$python" -m PyInstaller --noconfirm --clean --windowed --name "$name" \
  --osx-bundle-identifier org.nvdamac.screenreader \
  --collect-submodules nvdamac --collect-data nvdamac \
  --hidden-import AppKit --hidden-import Quartz --hidden-import ApplicationServices \
  --hidden-import AVFoundation --hidden-import Vision --hidden-import PyObjCTools.AppHelper \
  --add-binary "$stage/libspeechPlayer.dylib:nvdamac/speechplayer" \
  --add-binary "$stage/libespeak-ng.dylib:." \
  --add-binary "$stage/liblouis.dylib:." \
  --add-data "$data_dir:espeak-ng-data" \
  --add-data "$stage/louis:liblouis-data" \
  --distpath dist --workpath build/pyinstaller --specpath build \
  "$here/build/launcher.py"

app="dist/$name.app"
plist="$app/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$version" "$plist"
plutil -replace CFBundleVersion -string "$version" "$plist"
plutil -replace LSUIElement -bool true "$plist"                     # no Dock icon, as a screen reader
plutil -replace LSMinimumSystemVersion -string "13.0" "$plist"
plutil -replace NSAppleEventsUsageDescription -string "NVDA for Mac reads the apps you use." "$plist"
plutil -replace NSScreenCaptureUsageDescription -string "NVDA for Mac recognises text on the screen (OCR)." "$plist" 2>/dev/null || true
# PyInstaller rewrites library search paths; PyObjC's CoreMedia/AVFoundation modules then miss the
# system Swift libraries (@rpath/libswift*.dylib live in /usr/lib/swift), and the macOS voices fail to
# load. Give every binary that needs them that path back.
while IFS= read -r -d '' binary; do
  if otool -L "$binary" 2>/dev/null | grep -q "@rpath/libswift"; then
    install_name_tool -add_rpath /usr/lib/swift "$binary" || echo "rpath not added: $binary"
  fi
done < <(find "$app/Contents" -type f \( -name "*.so" -o -name "*.dylib" \) -print0)
codesign --force --deep --sign - "$app"

# The app checks itself before it is packed: its parts load, and it really starts.
"$app/Contents/MacOS/$name" --self-test
# Switching synthesizers the way a user does (the Settings dialog's combo box) must not crash the app.
if ! NVDAMAC_CONFIG_DIR="$(mktemp -d)" "$app/Contents/MacOS/$name" --test-synths > build/synths.log 2>&1; then
  cat build/synths.log; echo "--- app log"; cat "$HOME/Library/Logs/nvda-mac.log" 2>/dev/null | tail -60; exit 1
fi
cat build/synths.log
grep -q "synth test done" build/synths.log
log_file="$HOME/Library/Logs/nvda-mac.log"
rm -f "$log_file"
NVDAMAC_CONFIG_DIR="$(mktemp -d)" "$app/Contents/MacOS/$name" --no-speech -v &
pid=$!
for _ in $(seq 1 40); do
  if grep -q "NVDA for Mac is running\|waiting for the\|could not start" "$log_file" 2>/dev/null; then break; fi
  if ! kill -0 "$pid" 2>/dev/null; then break; fi
  sleep 1
done
kill "$pid" 2>/dev/null || true
wait "$pid" 2>/dev/null || true
echo "--- app log"; cat "$log_file" || true; echo "---"
grep -q "NVDA for Mac is running\|waiting for the" "$log_file"
if grep -q "Traceback\|could not start" "$log_file"; then echo "the app failed to start"; exit 1; fi

# .dmg: the app and a link to Applications.
dmg_stage=build/dmg
mkdir -p "$dmg_stage"
cp -R "$app" "$dmg_stage/"
ln -s /Applications "$dmg_stage/Applications"
# hdiutil sometimes fails with "Resource busy" on build machines: try again.
for attempt in 1 2 3 4 5; do
  if hdiutil create -volname "$name $version" -srcfolder "$dmg_stage" -ov -format UDZO \
      "dist/NVDA-for-Mac-$version-$arch.dmg"; then break; fi
  if [ "$attempt" = 5 ]; then exit 1; fi
  sleep $((attempt * 5))
done

# .pkg: installs the app into /Applications.
pkgbuild --component "$app" --install-location /Applications --identifier org.nvdamac.screenreader \
  --version "$version" "dist/NVDA-for-Mac-$version-$arch.pkg"

ls -la dist
