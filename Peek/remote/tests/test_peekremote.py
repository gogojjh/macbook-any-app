"""peekremote 的单元测试。运行：python3 -m unittest discover -s Peek/remote/tests"""

from __future__ import annotations

import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import peekremote  # noqa: E402
from peekremote import Agent, ProtocolError  # noqa: E402

TOKEN = "secret-token"


def write(path: Path, data: bytes, mtime: float = 1_700_000_000.0) -> None:
    path.write_bytes(data)
    os.utime(path, (mtime, mtime))


class FormatTests(unittest.TestCase):
    def test_supported_and_video(self):
        self.assertTrue(peekremote.is_supported("A.JPG"))
        self.assertTrue(peekremote.is_supported("clip.mov"))
        self.assertFalse(peekremote.is_supported("notes.txt"))
        self.assertTrue(peekremote.is_video("clip.MP4"))
        self.assertFalse(peekremote.is_video("a.gif"))

    def test_natural_sort(self):
        names = ["img10.png", "IMG2.png", "img1.png", "b.jpg"]
        self.assertEqual(sorted(names, key=peekremote.natural_key), ["b.jpg", "img1.png", "IMG2.png", "img10.png"])

    def test_scan_skips_hidden_unsupported_and_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ["b.png", "a10.jpg", "a2.jpg", ".hidden.png", "notes.txt"]:
                (root / name).write_bytes(b"x")
            (root / "folder.png").mkdir()
            self.assertEqual(peekremote.scan(directory), ["a2.jpg", "a10.jpg", "b.png"])

    def test_valid_names(self):
        for name in ["a.png", "照片 1.jpg"]:
            self.assertTrue(peekremote.is_valid_name(name), name)
        for name in ["", ".", "..", ".a.png", "a/b.png", "a\\b.png", None, 3]:
            self.assertFalse(peekremote.is_valid_name(name), name)

    def test_valid_directories(self):
        self.assertTrue(peekremote.is_valid_directory("/home/jjiao/pics"))
        self.assertTrue(peekremote.is_valid_directory("/"))
        for path in ["relative/pics", "/home/../etc", "/home//x", "/home/./x", None]:
            self.assertFalse(peekremote.is_valid_directory(path), path)

    def test_transfer_order_starts_at_target_and_spreads_out(self):
        names = ["1", "2", "3", "4", "5", "6"]
        self.assertEqual(peekremote.transfer_order(names, "3"), ["3", "4", "2", "5", "1", "6"])


class AgentPlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cache = Path(self.temp.name)
        self.opened = []
        self.agent = Agent(self.cache, TOKEN, self.opened.append)

    def tearDown(self):
        self.temp.cleanup()

    def test_cache_directory_mirrors_remote_path(self):
        self.assertEqual(
            self.agent.cache_directory("pc/1", "/home/u/pics"), self.cache / "pc_1" / "home" / "u" / "pics"
        )

    def test_plan_skips_unchanged_and_large_background_files(self):
        folder = self.cache / "f"
        folder.mkdir()
        write(folder / "same.png", b"abc", 1_700_000_000.0)
        write(folder / "changed.png", b"abc", 1_700_000_000.0)
        big = peekremote.MAX_BACKGROUND_SIZE + 1
        files = [
            {"name": "big.mp4", "size": big, "mtime": 1},
            {"name": "changed.png", "size": 4, "mtime": 1_700_000_000_000},
            {"name": "new.png", "size": 1, "mtime": 1},
            {"name": "same.png", "size": 3, "mtime": 1_700_000_000_000},
        ]
        self.assertEqual(Agent._plan(folder, "new.png", files), ["new.png", "changed.png"])
        self.assertEqual(Agent._plan(folder, "big.mp4", files), ["big.mp4", "changed.png", "new.png"])

    def test_prune_removes_old_folders_only(self):
        old = self.cache / "host" / "old"
        fresh = self.cache / "host" / "fresh"
        for folder in (old, fresh):
            folder.mkdir(parents=True)
            (folder / "a.png").write_bytes(b"x")
            (folder / peekremote.MARKER).touch()
        stale = time.time() - peekremote.CACHE_MAX_AGE - 10
        os.utime(old / peekremote.MARKER, (stale, stale))
        self.agent.prune()
        self.assertFalse(old.exists())
        self.assertTrue((fresh / "a.png").exists())


class EndToEndTests(unittest.TestCase):
    """本机起一个接收端，用 push 把临时文件夹发过去。"""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.cache = root / "cache"
        self.source = root / "source"
        self.source.mkdir()
        self.opened = []
        self.agent = Agent(self.cache, TOKEN, self.opened.append)
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]
        self.errors = []
        self.handled = threading.Semaphore(0)
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        while True:
            try:
                connection, _ = self.listener.accept()
            except OSError:
                return
            stream = connection.makefile("rwb")
            try:
                self.agent.handle(stream)
            except ProtocolError as error:
                self.errors.append(str(error))
            finally:
                stream.close()
                connection.close()
                self.handled.release()

    def tearDown(self):
        self.listener.close()
        self.temp.cleanup()

    def push(self, target, token=TOKEN):
        """发送并等接收端处理完这次连接。"""
        ready = []
        try:
            sent = peekremote.push(
                str(self.source), target, token, port=self.port, host="pc", on_target_ready=ready.append
            )
        finally:
            self.assertTrue(self.handled.acquire(timeout=5))
        return sent, ready

    def cached(self, name=""):
        return self.agent.cache_directory("pc", str(self.source)) / name

    def test_sends_folder_opens_target_and_skips_unchanged_files(self):
        write(self.source / "a.png", b"aaa", 1_700_000_000.5)
        write(self.source / "b.jpg", b"bbbb")
        (self.source / "notes.txt").write_bytes(b"ignored")

        sent, ready = self.push("b.jpg")
        self.assertEqual(sent, 2)
        self.assertEqual(ready, [1])
        self.assertEqual(self.opened, [self.cached("b.jpg")])
        self.assertEqual(self.cached("a.png").read_bytes(), b"aaa")
        self.assertEqual(self.cached("a.png").stat().st_mtime_ns // 1_000_000, 1_700_000_000_500)
        self.assertFalse(self.cached("notes.txt").exists())
        self.assertTrue(self.cached(peekremote.MARKER).exists())

        # 第二次：没有改动的文件不再发送，目标文件直接打开。
        sent, ready = self.push("a.png")
        self.assertEqual(sent, 0)
        self.assertEqual(ready, [0])
        self.assertEqual(self.opened[-1], self.cached("a.png"))

    def test_removes_files_deleted_on_the_remote(self):
        write(self.source / "a.png", b"a")
        write(self.source / "b.png", b"b")
        self.push("a.png")
        (self.source / "b.png").unlink()
        self.push("a.png")
        self.assertEqual(peekremote.scan(str(self.cached())), ["a.png"])

    def test_wrong_token_is_rejected(self):
        write(self.source / "a.png", b"a")
        with self.assertRaises(ProtocolError):
            self.push("a.png", token="wrong")
        self.assertEqual(self.opened, [])
        self.assertFalse(self.cache.exists())


if __name__ == "__main__":
    unittest.main()
