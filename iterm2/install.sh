#!/bin/bash
# 安装 Terminator 风格的 iTerm2 配置。需要先退出 iTerm2。
# 撤销方法见 docs/superpowers/plans/2026-11-25-iterm2-terminator.md 的“撤销”一节。
set -euo pipefail
cd "$(dirname "$0")"

DOMAIN=com.googlecode.iterm2
GUID=FD5A0F6C-742A-4CFE-A72A-94C817BC3E50
PROFILE_DIR="$HOME/Library/Application Support/iTerm2/DynamicProfiles"

# iTerm2 退出时会把内存里的设置写回偏好文件，运行中修改会被覆盖。
if pgrep -x iTerm2 >/dev/null; then
  echo "请先退出 iTerm2（⌘Q），再运行本脚本。" >&2
  exit 1
fi

python3 -I check_profile.py terminator.json

mkdir -p backup
BACKUP="backup/$DOMAIN.$(date +%Y%m%d-%H%M%S).plist"
defaults export "$DOMAIN" "$BACKUP"
echo "已备份偏好设置到 iterm2/$BACKUP"

mkdir -p "$PROFILE_DIR"
cp terminator.json "$PROFILE_DIR/terminator.json"

defaults write "$DOMAIN" "Default Bookmark Guid" -string "$GUID"
defaults write "$DOMAIN" FocusFollowsMouse -bool true
defaults write "$DOMAIN" CopySelection -bool true

echo "安装完成。打开 iTerm2，新窗口会使用 Terminator 配置。"
