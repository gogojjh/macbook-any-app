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

# 在每个主机条目里加一行 RemoteForward。直接用 IP 登录（ssh jjiao@10.42.0.1）不会匹配别名条目，
# 所以再为这些条目的 HostName 加一个只含转发的条目。已经有的跳过。
CONFIG="$HOME/.ssh/config"
BACKUP="$CONFIG.peek-backup-$(date +%Y%m%d%H%M%S)"
cp "$CONFIG" "$BACKUP"
/usr/bin/python3 - "$CONFIG" "$PORT" "${HOSTS[@]}" <<'EOF'
import re, sys
path, port, hosts = sys.argv[1], sys.argv[2], sys.argv[3:]
lines = open(path).read().splitlines(keepends=True)
forward = f"RemoteForward 127.0.0.1:{port} 127.0.0.1:{port}"

# 按 Host/Match 行切成条目：(模式列表, 起始行, 结束行)
blocks, start, patterns = [], None, None
for number, line in enumerate(lines + ["Host \n"]):
    match = re.match(r"\s*(Host|Match)\s+(.*)", line, re.IGNORECASE)
    if match:
        if start is not None:
            blocks.append((patterns, start, number))
        start = number
        patterns = match.group(2).split() if match.group(1).lower() == "host" else []

def forwards(block):
    return any(f"127.0.0.1:{port}" in line for line in lines[block[1]:block[2]])

def option(block, key):
    for line in lines[block[1] + 1:block[2]]:
        found = re.match(rf"\s*{key}\s+(\S+)", line, re.IGNORECASE)
        if found:
            return found.group(1)

insert, changed, addresses = {}, [], []
for block in blocks:
    if len(block[0]) == 1 and block[0][0] in hosts:
        if not forwards(block):
            insert[block[1]] = f"  {forward}\n"
            changed.append(block[0][0])
        address = option(block, "HostName")
        if address and address not in addresses:
            addresses.append(address)
covered = {pattern for block in blocks if forwards(block) for pattern in block[0]}
uncovered = [address for address in addresses if address not in covered]

output = []
for number, line in enumerate(lines):
    output.append(line)
    if number in insert:
        output.append(insert[number])
if uncovered:
    if output and not output[-1].endswith("\n"):
        output.append("\n")
    output.append(f"\n# Peek：直接用 IP 登录时也转发到 Mac 上的 peek-agent\nHost {' '.join(uncovered)}\n  {forward}\n")
    changed += uncovered
missing = [host for host in hosts if not any(block[0] == [host] for block in blocks)]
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
