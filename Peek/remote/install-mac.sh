#!/bin/bash
# 在 Mac 上安装远程打开所需的部分：
#   1. 编译并安装 Peek.app
#   2. 生成共享口令 ~/.config/peek/token
#   3. 安装常驻服务 peek-agent（LaunchAgent local.peek.agent）
#   4. 在 ~/.ssh/config 的指定主机条目里加上端口转发（先备份）
# 用法：Peek/remote/install-mac.sh [主机名 ...]，默认 zsj-local-pc-wire zsj-local-pc
set -euo pipefail
cd "$(dirname "$0")/.."

HOSTS=("$@")
if [[ ${#HOSTS[@]} -eq 0 ]]; then
  HOSTS=(zsj-local-pc-wire zsj-local-pc)
fi
PORT=52741
SUPPORT="$HOME/Library/Application Support/Peek/remote"
LABEL=local.peek.agent
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

./scripts/build-app.sh --install

TOKEN="$HOME/.config/peek/token"
if [[ ! -s "$TOKEN" ]]; then
  mkdir -p "$(dirname "$TOKEN")"
  (umask 077 && /usr/bin/python3 -c 'import secrets; print(secrets.token_hex(32))' > "$TOKEN")
  echo "已生成口令 $TOKEN"
fi
chmod 600 "$TOKEN"

mkdir -p "$SUPPORT" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cp remote/peekremote.py remote/peek_agent.py "$SUPPORT/"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>$SUPPORT/peek_agent.py</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/peek-agent.log</string>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/peek-agent.log</string>
</dict>
</plist>
EOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "已启动 peek-agent，日志在 ~/Library/Logs/peek-agent.log"

# 在每个主机条目的 Host 行之后加一行 RemoteForward，已经有的跳过。
CONFIG="$HOME/.ssh/config"
BACKUP="$CONFIG.peek-backup-$(date +%Y%m%d%H%M%S)"
cp "$CONFIG" "$BACKUP"
/usr/bin/python3 - "$CONFIG" "$PORT" "${HOSTS[@]}" <<'EOF'
import re, sys
path, port, hosts = sys.argv[1], sys.argv[2], sys.argv[3:]
lines = open(path).read().splitlines(keepends=True)
forward = f"RemoteForward 127.0.0.1:{port} 127.0.0.1:{port}"
output, current, changed = [], None, []
for number, line in enumerate(lines):
    match = re.match(r"\s*Host\s+(.+)", line, re.IGNORECASE)
    if match:
        current = match.group(1).split()
    output.append(line)
    if match and len(current) == 1 and current[0] in hosts:
        block = []
        for following in lines[number + 1:]:
            if re.match(r"\s*(Host|Match)\s", following, re.IGNORECASE):
                break
            block.append(following)
        if not any(f"127.0.0.1:{port}" in entry for entry in block):
            output.append(f"  {forward}\n")
            changed.append(current[0])
missing = [host for host in hosts if not any(re.match(rf"\s*Host\s+{re.escape(host)}\s*$", l, re.IGNORECASE) for l in lines)]
open(path, "w").write("".join(output))
print("已在 ~/.ssh/config 加上端口转发：" + ("、".join(changed) if changed else "无需修改"))
if missing:
    print("~/.ssh/config 里没有这些主机：" + "、".join(missing))
EOF
if cmp -s "$CONFIG" "$BACKUP"; then
  rm "$BACKUP"
else
  echo "原文件备份在 $BACKUP"
fi

# 已有的 ssh 复用连接不会带上新的端口转发。让它们不再接受新会话（已开的会话不受影响），下次登录时建立带转发的新连接。
for host in "${HOSTS[@]}"; do
  ssh -O stop "$host" 2>/dev/null || true
done
echo "完成。重新 ssh 登录（或在 VS Code 里重新连接）后，在远程运行 peek 即可。"
