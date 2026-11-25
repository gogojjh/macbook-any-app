#!/bin/bash
# 编译 release 版本并打包成 build/Peek.app。
# 加 --install 参数时同时复制到 /Applications。
set -euo pipefail
cd "$(dirname "$0")/.."

swift build -c release
BIN="$(swift build -c release --show-bin-path)/Peek"

APP=build/Peek.app
rm -rf "$APP" build/AppIcon.iconset
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/Peek"
strip -x "$APP/Contents/MacOS/Peek"
cp Resources/Info.plist "$APP/Contents/Info.plist"

swift scripts/make-icon.swift build/AppIcon.iconset
iconutil -c icns build/AppIcon.iconset -o "$APP/Contents/Resources/AppIcon.icns"
rm -rf build/AppIcon.iconset

# 本地使用的临时签名，让系统允许直接打开。
codesign --force --sign - "$APP"

echo "已生成 $APP（$(du -sh "$APP" | cut -f1)）"

if [[ "${1:-}" == "--install" ]]; then
  # 先复制到临时名，复制成功后再替换，失败时旧版本仍在。
  rm -rf /Applications/Peek.app.new
  cp -R "$APP" /Applications/Peek.app.new
  rm -rf /Applications/Peek.app
  mv /Applications/Peek.app.new /Applications/Peek.app
  # 让访达的“打开方式”菜单马上认出 Peek。
  /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f /Applications/Peek.app
  echo "已安装到 /Applications/Peek.app"
fi
