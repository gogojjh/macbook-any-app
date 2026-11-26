#!/usr/bin/env python3
"""Mac 端常驻服务：接收远程机器上 peek 命令发来的文件，存进缓存后用 Peek 打开。

只监听 127.0.0.1，远程机器通过 ssh 的 RemoteForward 连进来。由 LaunchAgent 启动。
"""

from __future__ import annotations

import socketserver
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import peekremote  # noqa: E402

CACHE_ROOT = Path.home() / "Library" / "Caches" / "Peek" / "Remote"


def open_in_peek(path: Path) -> None:
    subprocess.run(["open", "-a", "Peek", str(path)], check=False)


class Handler(socketserver.BaseRequestHandler):
    agent: peekremote.Agent

    def handle(self) -> None:
        self.request.settimeout(120)
        stream = self.request.makefile("rwb")
        try:
            self.agent.handle(stream)
        except (peekremote.ProtocolError, OSError) as error:
            print(f"peek-agent: {error}", file=sys.stderr, flush=True)
        finally:
            stream.close()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> int:
    token = peekremote.read_token(peekremote.default_token_path())
    if not token:
        print(f"peek-agent: 没有口令文件 {peekremote.default_token_path()}", file=sys.stderr)
        return 1
    Handler.agent = peekremote.Agent(CACHE_ROOT, token, open_in_peek)
    with Server(("127.0.0.1", peekremote.PORT), Handler) as server:
        print(f"peek-agent: 监听 127.0.0.1:{peekremote.PORT}", file=sys.stderr, flush=True)
        server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
