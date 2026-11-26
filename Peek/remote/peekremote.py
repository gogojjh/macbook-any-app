"""Peek 远程打开：两端共用的格式列表、文件夹扫描、传输协议和 Mac 端的接收逻辑。

远程机器上的 peek 命令通过 ssh 的 RemoteForward 连到 Mac 上的 peek_agent，
先发文件清单，Mac 回复需要哪些文件，客户端再依次发送文件内容。
每条消息是一行 JSON，文件内容紧跟在它自己的消息后面。

要同时兼容 macOS 自带的 Python 3.9 和 Ubuntu 24.04 的 Python 3.12。
"""

from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import socket
import time
from pathlib import Path
from typing import BinaryIO, Callable, Dict, List, Optional, Tuple

PORT = 52741
PROTOCOL_VERSION = 1
# 后台同步时跳过超过这个大小的文件（用户点开的那个除外）。
MAX_BACKGROUND_SIZE = 500 * 1000 * 1000
# 缓存文件夹超过这么久没被请求过就删除。
CACHE_MAX_AGE = 7 * 24 * 3600
MARKER = ".peek-synced"
MAX_MESSAGE = 64 * 1024 * 1024
CHUNK = 1024 * 1024

# 与 Mac 版 PeekCore/SupportedTypes.swift 保持一致。
IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "heic", "heif", "webp", "tif", "tiff", "bmp", "gif"}
VIDEO_EXTENSIONS = {"mp4", "mov", "m4v"}
ANIMATABLE_EXTENSIONS = {"gif", "png", "webp"}
EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS


class ProtocolError(Exception):
    """对方发来的消息不合规，或者口令不对。"""


# MARK: 格式与文件夹


def extension(name: str) -> str:
    return os.path.splitext(name)[1][1:].lower()


def is_supported(name: str) -> bool:
    return extension(name) in EXTENSIONS


def is_video(name: str) -> bool:
    return extension(name) in VIDEO_EXTENSIONS


def natural_key(name: str) -> list:
    """近似访达的排序：数字按数值比较，字母不分大小写。"""
    parts = re.split(r"(\d+)", name.casefold())
    return [(0, int(part), part) if part.isdigit() else (1, 0, part) for part in parts]


def scan(directory: str) -> List[str]:
    """文件夹里受支持格式的普通文件名，跳过隐藏文件，按自然顺序排序。"""
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return []
    names = [
        entry.name
        for entry in entries
        if not entry.name.startswith(".") and is_supported(entry.name) and entry.is_file()
    ]
    return sorted(names, key=natural_key)


def is_valid_name(name: object) -> bool:
    """只接受单层、不隐藏的文件名，防止写到缓存文件夹以外。"""
    return (
        isinstance(name, str)
        and name not in ("", ".", "..")
        and not name.startswith(".")
        and "/" not in name
        and "\\" not in name
        and "\0" not in name
    )


def is_valid_directory(path: object) -> bool:
    """远程文件夹必须是规范化的绝对路径，不含 ..。"""
    if not isinstance(path, str) or not path.startswith("/") or "\0" in path:
        return False
    return os.path.normpath(path) in (path, path.rstrip("/")) and ".." not in path.split("/")


def transfer_order(names: List[str], target: str) -> List[str]:
    """按在文件夹里的位置，先目标文件，其余由近到远，同样远时先后面的。names 须已排好序。"""
    position = {name: index for index, name in enumerate(names)}
    center = position.get(target, 0)
    return sorted(names, key=lambda name: (abs(position[name] - center), position[name] < center))


def mtime_ms(stat: os.stat_result) -> int:
    return stat.st_mtime_ns // 1_000_000


# MARK: 消息


def send_message(stream: BinaryIO, message: dict) -> None:
    stream.write(json.dumps(message, ensure_ascii=False).encode() + b"\n")
    stream.flush()


def read_message(stream: BinaryIO) -> dict:
    line = stream.readline(MAX_MESSAGE + 1)
    if not line:
        raise ProtocolError("连接已关闭")
    if len(line) > MAX_MESSAGE or not line.endswith(b"\n"):
        raise ProtocolError("消息太长")
    try:
        message = json.loads(line)
    except ValueError as error:
        raise ProtocolError(f"消息不是 JSON：{error}") from error
    if not isinstance(message, dict):
        raise ProtocolError("消息格式不对")
    return message


# MARK: 客户端（远程机器）


def manifest(directory: str, token: str, target: str, host: Optional[str] = None) -> dict:
    files = []
    for name in scan(directory):
        try:
            stat = os.stat(os.path.join(directory, name))
        except OSError:
            continue
        files.append({"name": name, "size": stat.st_size, "mtime": mtime_ms(stat)})
    return {
        "version": PROTOCOL_VERSION,
        "token": token,
        "host": host or socket.gethostname(),
        "dir": directory,
        "target": target,
        "files": files,
    }


def push(
    directory: str,
    target: str,
    token: str,
    port: int = PORT,
    host: Optional[str] = None,
    on_target_ready: Optional[Callable[[int], None]] = None,
) -> int:
    """把文件夹发给 Mac。目标文件已在 Mac 上打开后调用 on_target_ready(剩余文件数)，
    调用方可以在这里转入后台。返回实际发送的文件数。连不上时抛出 OSError。"""
    connection = socket.create_connection(("127.0.0.1", port), timeout=10)
    connection.settimeout(None)
    stream = connection.makefile("rwb")
    try:
        send_message(stream, manifest(directory, token, target, host))
        reply = read_message(stream)
        if not reply.get("ok"):
            raise ProtocolError(str(reply.get("error", "Mac 端拒绝了请求")))
        need = [name for name in reply.get("need", []) if is_valid_name(name)]
        sent = 0
        if target not in need and on_target_ready:
            on_target_ready(len(need))
        for name in need:
            path = os.path.join(directory, name)
            try:
                file = open(path, "rb")
            except OSError:
                send_message(stream, {"name": name, "size": -1})
                continue
            with file:
                size = os.fstat(file.fileno()).st_size
                send_message(stream, {"name": name, "size": size})
                remaining = size
                while remaining > 0:
                    chunk = file.read(min(CHUNK, remaining))
                    if not chunk:
                        raise ProtocolError(f"{name} 在发送时变短了")
                    stream.write(chunk)
                    remaining -= len(chunk)
                stream.flush()
            sent += 1
            if name == target:
                # 等 Mac 确认写完并打开后再返回，避免终端提示早于窗口出现。
                read_message(stream)
                if on_target_ready:
                    on_target_ready(len(need) - 1)
        return sent
    finally:
        stream.close()
        connection.close()


# MARK: Mac 端


class Agent:
    """处理一次连接：校验口令，回复需要的文件，接收文件并打开目标文件。"""

    def __init__(self, cache_root: Path, token: str, opener: Callable[[Path], None]):
        self.cache_root = Path(cache_root)
        self.token = token
        self.opener = opener

    def cache_directory(self, host: str, directory: str) -> Path:
        safe_host = re.sub(r"[^A-Za-z0-9._-]", "_", host) or "remote"
        return self.cache_root / safe_host / directory.lstrip("/")

    def handle(self, stream: BinaryIO) -> None:
        try:
            request = read_message(stream)
            folder, target, files = self._validate(request)
        except ProtocolError as error:
            send_message(stream, {"ok": False, "error": str(error)})
            return

        folder.mkdir(parents=True, exist_ok=True)
        (folder / MARKER).touch()
        self.prune(keep=folder)
        expected = {item["name"]: item for item in files}
        self._remove_stale(folder, set(expected))
        need = self._plan(folder, target, files)
        send_message(stream, {"ok": True, "need": need})
        if target not in need:
            self.opener(folder / target)

        remaining = set(need)
        while remaining:
            header = read_message(stream)
            name = header.get("name")
            size = header.get("size")
            if name not in remaining or not isinstance(size, int):
                raise ProtocolError(f"意外的文件：{name!r}")
            remaining.discard(name)
            if size < 0:
                continue
            path = folder / name
            self._receive(stream, path, size, expected[name]["mtime"])
            if name == target:
                self.opener(path)
                send_message(stream, {"opened": name})

    def _validate(self, request: dict) -> Tuple[Path, str, List[dict]]:
        if request.get("version") != PROTOCOL_VERSION:
            raise ProtocolError("协议版本不一致，请在两端重新安装 Peek")
        token = request.get("token")
        if not isinstance(token, str) or not hmac.compare_digest(token, self.token):
            raise ProtocolError("口令不对，请重新运行 Peek/linux/install.sh")
        host, directory, target = request.get("host"), request.get("dir"), request.get("target")
        if not isinstance(host, str) or not is_valid_directory(directory):
            raise ProtocolError("文件夹路径不合规")
        files = request.get("files")
        if not isinstance(files, list):
            raise ProtocolError("文件清单不合规")
        for item in files:
            if not (
                isinstance(item, dict)
                and is_valid_name(item.get("name"))
                and is_supported(item["name"])
                and isinstance(item.get("size"), int)
                and isinstance(item.get("mtime"), int)
            ):
                raise ProtocolError(f"文件清单里有不合规的项：{item!r}")
        if target not in {item["name"] for item in files}:
            raise ProtocolError("目标文件不在清单里")
        return self.cache_directory(host, directory), target, files

    @staticmethod
    def _plan(folder: Path, target: str, files: List[dict]) -> List[str]:
        """缓存里大小和修改时间都相同的不传，后台文件超过上限的不传。"""
        need = set()
        for item in files:
            name = item["name"]
            try:
                stat = (folder / name).stat()
                if stat.st_size == item["size"] and mtime_ms(stat) == item["mtime"]:
                    continue
            except OSError:
                pass
            if name != target and item["size"] > MAX_BACKGROUND_SIZE:
                continue
            need.add(name)
        order = transfer_order([item["name"] for item in files], target)
        return [name for name in order if name in need]

    @staticmethod
    def _remove_stale(folder: Path, names: set) -> None:
        """远程已删除或改名的文件，从缓存里也删掉。"""
        for name in scan(str(folder)):
            if name not in names:
                (folder / name).unlink(missing_ok=True)

    @staticmethod
    def _receive(stream: BinaryIO, path: Path, size: int, mtime: int) -> None:
        """先写到隐藏的临时文件，写完再改名，Peek 不会看到写了一半的文件。"""
        # 同一文件夹可能同时有两个请求在写，临时文件名要互不相同。
        temporary = path.with_name(f".{path.name}.{secrets.token_hex(4)}.partial")
        try:
            with open(temporary, "wb") as file:
                remaining = size
                while remaining > 0:
                    chunk = stream.read(min(CHUNK, remaining))
                    if not chunk:
                        raise ProtocolError(f"{path.name} 没有传完")
                    file.write(chunk)
                    remaining -= len(chunk)
            os.utime(temporary, ns=(time.time_ns(), mtime * 1_000_000))
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    def prune(self, keep: Optional[Path] = None, now: Optional[float] = None) -> None:
        """删除超过 CACHE_MAX_AGE 没被请求过的缓存文件夹里的文件，再删掉空文件夹。"""
        now = time.time() if now is None else now
        if not self.cache_root.exists():
            return
        for marker in list(self.cache_root.rglob(MARKER)):
            folder = marker.parent
            if folder == keep:
                continue
            try:
                if now - marker.stat().st_mtime <= CACHE_MAX_AGE:
                    continue
            except OSError:
                continue
            for name in scan(str(folder)):
                (folder / name).unlink(missing_ok=True)
            marker.unlink(missing_ok=True)
        # 自底向上删除空文件夹。
        for current, _, _ in sorted(os.walk(self.cache_root), key=lambda entry: -len(entry[0])):
            path = Path(current)
            if path != self.cache_root and not any(path.iterdir()):
                path.rmdir()


def read_token(path: Path) -> Optional[str]:
    try:
        token = Path(path).read_text().strip()
    except OSError:
        return None
    return token or None


def default_token_path() -> Path:
    return Path.home() / ".config" / "peek" / "token"
