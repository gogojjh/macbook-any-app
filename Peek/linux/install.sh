#!/bin/bash
# 在 Mac 上运行：把 Ubuntu 版 Peek 装到指定主机，并复制共享口令。
# 用法：Peek/linux/install.sh 主机名（~/.ssh/config 里的名字，例如 zsj-local-pc-wire）
# 先在 Mac 上运行 Peek/remote/install-mac.sh 生成口令。
set -euo pipefail
cd "$(dirname "$0")/.."

HOST="${1:?用法：$0 主机名}"
TOKEN="$HOME/.config/peek/token"
if [[ ! -s "$TOKEN" ]]; then
  echo "没有口令文件 $TOKEN，请先运行 Peek/remote/install-mac.sh" >&2
  exit 1
fi

echo "检查 $HOST 上的依赖……"
ssh "$HOST" 'python3 - <<EOF
import shutil, sys
missing = []
try:
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk
except Exception:
    missing.append("python3-gi gir1.2-gtk-4.0")
try:
    import PIL
except ImportError:
    missing.append("python3-pil")
if not shutil.which("ffmpeg"):
    missing.append("ffmpeg（视频缩略图）")
if missing:
    print("缺少：" + "、".join(missing) + "。可以用 sudo apt install 安装，桌面版需要它们，发到 Mac 打开不需要。")
EOF'

ssh "$HOST" 'mkdir -p ~/.local/share/peek ~/.local/bin ~/.local/share/applications'
scp -q linux/peekcore.py linux/peek_gtk.py linux/peek linux/peek.desktop remote/peekremote.py "$HOST:.local/share/peek/"
ssh "$HOST" 'cd ~/.local/share/peek && chmod 644 peekcore.py peek_gtk.py peekremote.py peek.desktop && chmod 755 peek'
ssh "$HOST" 'umask 077 && mkdir -p ~/.config/peek && cat > ~/.config/peek/token && chmod 600 ~/.config/peek/token' < "$TOKEN"

# 只把 Peek 加进“打开方式”，不改默认程序。在没有默认设置的类型上，桌面会选第一个能打开的程序，
# 新装的 Peek 可能被选中，所以先记下安装前的默认程序，装好后把被换掉的写回去。
ssh "$HOST" 'bash -s' <<'REMOTE'
set -euo pipefail
apps=~/.local/share/applications
desktop=$apps/local.peek.Peek.desktop
ln -sf ~/.local/share/peek/peek ~/.local/bin/peek
if [[ -z "${XDG_CURRENT_DESKTOP:-}" ]]; then
  shell=$(pgrep -u "$(id -u)" -x gnome-shell | head -1 || true)
  if [[ -n "$shell" ]]; then
    XDG_CURRENT_DESKTOP=$(tr '\0' '\n' < "/proc/$shell/environ" | sed -n 's/^XDG_CURRENT_DESKTOP=//p')
    export XDG_CURRENT_DESKTOP
  fi
fi
refresh() { if command -v update-desktop-database >/dev/null; then update-desktop-database "$apps"; fi; }
default_for() { LC_ALL=C gio mime "$1" 2>/dev/null | sed -n '1s/^Default application for .*: //p'; }
types=$(sed -n 's/^MimeType=//p' ~/.local/share/peek/peek.desktop | tr ';' ' ')
declare -A before
if command -v gio >/dev/null; then
  rm -f "$desktop"
  refresh
  for type in $types; do before[$type]=$(default_for "$type"); done
fi
sed "s|@PEEK_DIR@|$HOME/.local/share/peek|" ~/.local/share/peek/peek.desktop > "$desktop"
refresh
if command -v gio >/dev/null; then
  restored=() unclaimed=()
  for type in $types; do
    [[ "$(default_for "$type")" == local.peek.Peek.desktop ]] || continue
    if [[ -n "${before[$type]}" ]]; then
      gio mime "$type" "${before[$type]}" >/dev/null
      restored+=("$type→${before[$type]}")
    else
      unclaimed+=("$type")
    fi
  done
  if (( ${#restored[@]} )); then echo "保持原来的默认程序：${restored[*]}"; fi
  if (( ${#unclaimed[@]} )); then echo "这些类型原来没有程序能打开，现在默认用 Peek：${unclaimed[*]}"; fi
fi
REMOTE

echo "已安装到 $HOST：命令 ~/.local/bin/peek，桌面程序 Peek（在文件的“打开方式”里）"
