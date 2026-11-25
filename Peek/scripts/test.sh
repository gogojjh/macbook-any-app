#!/bin/bash
# 运行 PeekCore 的单元测试。
# Command Line Tools 不会自动找到 Swift Testing 的宏插件，这里显式指定路径。
set -euo pipefail
cd "$(dirname "$0")/.."

PLUGIN_DIR=/Library/Developer/CommandLineTools/usr/lib/swift/host/plugins/testing
if [[ -d "$PLUGIN_DIR" ]]; then
  swift test -Xswiftc -plugin-path -Xswiftc "$PLUGIN_DIR" "$@"
else
  swift test "$@"
fi
