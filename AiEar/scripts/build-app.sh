#!/bin/bash
# 编译 release 版本并打包成 build/AiEar.app。
# 加 --install 参数时同时安装到 /Applications 并启动。
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ ! -f Vendor/lib/libsherpa-onnx-c-api.dylib ]]; then
  echo "缺少 Vendor/lib，请先运行 scripts/fetch-deps.sh" >&2
  exit 1
fi

swift build -c release
BIN="$(swift build -c release --show-bin-path)/AiEar"

APP=build/AiEar.app
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Frameworks" "$APP/Contents/Resources"
cp "$BIN" "$APP/Contents/MacOS/AiEar"
strip -x "$APP/Contents/MacOS/AiEar"
# 去掉编译时指向 Vendor/lib 的路径，只从 App 包内的 Frameworks 加载动态库。
install_name_tool -delete_rpath "$PWD/Vendor/lib" "$APP/Contents/MacOS/AiEar"
cp Vendor/lib/libsherpa-onnx-c-api.dylib Vendor/lib/libonnxruntime.dylib "$APP/Contents/Frameworks/"
cp Resources/Info.plist "$APP/Contents/Info.plist"
# 写入构建时间和 git 提交，供“关于 AiEar”显示。CFBundleVersion 用提交数，随每次提交递增。
COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo 未知)"
if [[ -n "$(git status --porcelain -- . 2>/dev/null)" ]]; then COMMIT="$COMMIT（含未提交的改动）"; fi
plutil -replace CFBundleVersion -string "$(git rev-list --count HEAD 2>/dev/null || echo 1)" "$APP/Contents/Info.plist"
plutil -insert LocalBuildDate -string "$(date '+%Y-%m-%d %H:%M')" "$APP/Contents/Info.plist"
plutil -insert LocalGitCommit -string "$COMMIT" "$APP/Contents/Info.plist"

swift scripts/make-icon.swift build/AppIcon.iconset
iconutil -c icns build/AppIcon.iconset -o "$APP/Contents/Resources/AppIcon.icns"
rm -rf build/AppIcon.iconset

# 有自建的“AiEar Local”代码签名证书就用它签名，重新编译后辅助功能权限不会失效。
# 没有就用临时签名，每次重新编译后要重新授权。
IDENTITY="-"
if security find-identity -p codesigning | grep -q '"AiEar Local"'; then
  IDENTITY="AiEar Local"
else
  echo "提示：没有找到“AiEar Local”证书，使用临时签名。重新编译后需要重新打开辅助功能权限。" >&2
fi
codesign --force --sign "$IDENTITY" "$APP/Contents/Frameworks/"*.dylib
codesign --force --sign "$IDENTITY" "$APP"

echo "已生成 $APP（$(du -sh "$APP" | cut -f1)）"

if [[ "${1:-}" == "--install" ]]; then
  pkill -x AiEar || true
  # 先复制到临时名，复制成功后再替换，失败时旧版本仍在。
  rm -rf /Applications/AiEar.app.new
  cp -R "$APP" /Applications/AiEar.app.new
  rm -rf /Applications/AiEar.app
  mv /Applications/AiEar.app.new /Applications/AiEar.app
  open /Applications/AiEar.app
  echo "已安装到 /Applications/AiEar.app 并启动"
fi
