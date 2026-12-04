#!/bin/bash
# Build "Skill Hub.app" into ~/Applications
set -euo pipefail
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_DIR="$HOME/Applications/Skill Hub.app"
VENV="$REPO_DIR/.venv"

if [ ! -d "$VENV" ]; then
  echo "==> 创建虚拟环境"
  python3 -m venv "$VENV"
  "$VENV/bin/python" -m pip install -q --upgrade pip
  "$VENV/bin/python" -m pip install -q -r "$REPO_DIR/requirements.txt"
fi

echo "==> 组装 $APP_DIR"
rm -rf "$APP_DIR"
mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources"

cat > "$APP_DIR/Contents/MacOS/SkillHub" <<EOS
#!/bin/bash
LOG="\$HOME/Library/Logs/skillhub.log"
mkdir -p "\$(dirname "\$LOG")"
{
  echo "=== \$(date) launch from \$0 ==="
  echo "PATH=\$PATH"
  echo "PWD=\$(pwd)"
} >> "\$LOG" 2>&1
exec "$VENV/bin/python" "$REPO_DIR/app.py" >> "\$LOG" 2>&1
EOS
chmod +x "$APP_DIR/Contents/MacOS/SkillHub"

cat > "$APP_DIR/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>Skill Hub</string>
    <key>CFBundleDisplayName</key><string>Skill Hub</string>
    <key>CFBundleIdentifier</key><string>io.github.chendaawng.skillhub</string>
    <key>CFBundleVersion</key><string>0.1</string>
    <key>CFBundleShortVersionString</key><string>0.1</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleExecutable</key><string>SkillHub</string>
    <key>CFBundleIconFile</key><string>icon</string>
    <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
    <key>LSMinimumSystemVersion</key><string>12.0</string>
    <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST

if [ -f "$REPO_DIR/assets/icon.icns" ]; then
  cp "$REPO_DIR/assets/icon.icns" "$APP_DIR/Contents/Resources/icon.icns"
fi

xattr -dr com.apple.quarantine "$APP_DIR" 2>/dev/null || true
echo "==> 完成：$APP_DIR"
