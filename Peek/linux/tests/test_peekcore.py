"""peekcore 的单元测试。运行：python3 -m unittest discover -s Peek/linux/tests"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "linux"), str(ROOT / "remote")]

import peekcore  # noqa: E402
from peekcore import Folder, Metadata, PeekError, Transform  # noqa: E402

try:
    from PIL import Image
except ImportError:  # Mac 自带的 Python 没有 Pillow，跳过需要它的测试。
    Image = None

needs_pillow = unittest.skipIf(Image is None, "需要 Pillow")


class FolderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for name in ["a1.png", "a2.jpg", "a10.png", "notes.txt"]:
            (self.root / name).write_bytes(b"x")

    def tearDown(self):
        self.temp.cleanup()

    def test_opens_file_or_folder(self):
        folder = Folder(str(self.root / "a2.jpg"))
        self.assertEqual(folder.files, ["a1.png", "a2.jpg", "a10.png"])
        self.assertEqual(folder.index, 1)
        self.assertEqual(folder.title, "a2.jpg（2 / 3）")
        self.assertEqual(Folder(str(self.root)).current, "a1.png")

    def test_empty_folder_is_an_error(self):
        with tempfile.TemporaryDirectory() as empty, self.assertRaises(PeekError):
            Folder(empty)

    def test_navigation_does_not_wrap(self):
        folder = Folder(str(self.root / "a1.png"))
        self.assertFalse(folder.previous())
        self.assertTrue(folder.next())
        self.assertTrue(folder.next())
        self.assertFalse(folder.next())
        self.assertEqual(folder.current, "a10.png")
        self.assertEqual(folder.neighbors(), [str(self.root / "a2.jpg")])

    def test_remove_shows_next_then_previous(self):
        folder = Folder(str(self.root / "a2.jpg"))
        folder.remove(1)
        self.assertEqual(folder.current, "a10.png")
        folder.remove(1)
        self.assertEqual(folder.current, "a1.png")
        folder.remove(0)
        self.assertIsNone(folder.current)

    def test_remove_before_current_keeps_current(self):
        folder = Folder(str(self.root / "a10.png"))
        folder.remove(0)
        self.assertEqual(folder.current, "a10.png")

    def test_rename_keeps_extension_and_resorts(self):
        folder = Folder(str(self.root / "a1.png"))
        self.assertEqual(folder.rename(0, " z "), "z.png")
        self.assertTrue((self.root / "z.png").exists())
        self.assertEqual(folder.files, ["a2.jpg", "a10.png", "z.png"])
        self.assertEqual(folder.current, "z.png")

    def test_rename_rejects_invalid_and_existing_names(self):
        folder = Folder(str(self.root / "a1.png"))
        for name in ["", "  ", "a/b", "a:b", ".hidden"]:
            with self.assertRaises(PeekError, msg=name):
                folder.rename(0, name)
        with self.assertRaisesRegex(PeekError, "已有同名文件"):
            folder.rename(0, "A10.PNG")
        # 不在列表里但磁盘上已存在的同名项（这里是文件夹）也不能覆盖。
        (self.root / "dir.png").mkdir()
        with self.assertRaisesRegex(PeekError, "已有同名文件"):
            folder.rename(0, "dir")

    def test_rename_case_only(self):
        folder = Folder(str(self.root / "a1.png"))
        self.assertEqual(folder.rename(0, "A1"), "A1.png")
        self.assertIn("A1.png", os.listdir(self.root))

    def test_refresh_keeps_current(self):
        folder = Folder(str(self.root / "a2.jpg"))
        (self.root / "a0.png").write_bytes(b"x")
        folder.refresh()
        self.assertEqual(folder.current, "a2.jpg")
        (self.root / "a2.jpg").unlink()
        folder.refresh()
        self.assertEqual(folder.current, "a10.png")


class TransformTests(unittest.TestCase):
    def test_rotation_wraps(self):
        transform = Transform()
        for _ in range(4):
            transform = transform.rotated_clockwise()
        self.assertTrue(transform.is_identity)
        self.assertEqual(Transform().rotated_counterclockwise(), Transform(3))
        self.assertTrue(Transform(1).swaps_dimensions)

    def test_flips_are_involutions(self):
        for start in peekcore.EXIF_TABLE.values():
            self.assertEqual(start.flipped_horizontally().flipped_horizontally(), start)
            self.assertEqual(start.flipped_vertically().flipped_vertically(), start)
            self.assertEqual(start.flipped_horizontally().flipped_vertically(), Transform(start.quarter_turns + 2, start.mirrored))

    def test_exif_round_trip(self):
        for orientation in range(1, 9):
            self.assertEqual(Transform.from_exif(orientation).exif_orientation, orientation)
        self.assertEqual(Transform.from_exif(0), Transform())

    def test_applied_to_composes(self):
        rotate = Transform(1)
        self.assertEqual(rotate.applied_to(Transform.from_exif(6)), Transform(2))
        self.assertEqual(Transform(0, True).applied_to(Transform(1)), Transform(3, True))

    @needs_pillow
    def test_transform_matches_pillow_exif_orientations(self):
        """按 EXIF 表把像素变换后，应当与 Pillow 的 exif_transpose 结果一致。"""
        from PIL import ImageOps

        source = Image.new("RGB", (3, 2))
        source.putdata([(i * 20, 0, 0) for i in range(6)])
        for orientation in range(1, 9):
            exif = Image.Exif()
            exif[0x0112] = orientation
            buffer = io.BytesIO()
            source.save(buffer, "PNG", exif=exif.tobytes())
            expected = ImageOps.exif_transpose(Image.open(buffer))
            actual = peekcore._apply_pixels(source, Transform.from_exif(orientation))
            self.assertEqual(list(actual.getdata()), list(expected.getdata()), orientation)


class FormatTests(unittest.TestCase):
    def test_file_size(self):
        self.assertEqual(peekcore.format_file_size(999), "999 B")
        self.assertEqual(peekcore.format_file_size(1500), "1.5 KB")
        self.assertEqual(peekcore.format_file_size(2_345_678), "2.3 MB")
        self.assertEqual(peekcore.format_file_size(3_000_000_000), "3.0 GB")

    def test_date_exposure_duration(self):
        self.assertEqual(peekcore.format_date("2024:05:01 12:30:45"), "2024-05-01 12:30")
        self.assertEqual(peekcore.format_date("unknown"), "unknown")
        self.assertEqual(peekcore.format_exposure(0.004), "1/250 s")
        self.assertEqual(peekcore.format_exposure(2), "2 s")
        self.assertEqual(peekcore.format_duration(65), "1:05")
        self.assertEqual(peekcore.format_duration(3723), "1:02:03")

    def test_rows(self):
        metadata = Metadata(width=4, height=3, file_size=1500, f_number=1.8, iso=100, duration=None)
        self.assertEqual(
            metadata.rows("a.jpg"),
            [("文件名", "a.jpg"), ("尺寸", "4 × 3"), ("文件大小", "1.5 KB"), ("光圈", "f/1.8"), ("ISO", "100")],
        )
        video = Metadata(width=1920, height=1080, duration=65, file_size=10)
        self.assertEqual([title for title, _ in video.rows("v.mp4")], ["文件名", "尺寸", "时长", "文件大小"])


@needs_pillow
class SaveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def image(self):
        image = Image.new("RGB", (4, 2), "white")
        image.putpixel((0, 0), (255, 0, 0))
        return image

    def test_jpeg_without_exif_gets_orientation_and_same_pixels(self):
        path = self.root / "a.jpg"
        self.image().save(path, "JPEG", quality=95)
        scan = path.read_bytes()[path.read_bytes().index(b"\xff\xda") :]
        peekcore.save_transform(str(path), Transform(1))
        with Image.open(path) as saved:
            self.assertEqual(saved.getexif().get(0x0112), 6)
        self.assertTrue(path.read_bytes().endswith(scan))

    def test_jpeg_patches_existing_orientation(self):
        path = self.root / "a.jpg"
        exif = Image.Exif()
        exif[0x0112] = 6
        exif[0x0110] = "Camera"
        self.image().save(path, "JPEG", exif=exif.tobytes())
        size = path.stat().st_size
        peekcore.save_transform(str(path), Transform(1))
        with Image.open(path) as saved:
            self.assertEqual(saved.getexif().get(0x0112), 3)
            self.assertEqual(saved.getexif().get(0x0110), "Camera")
        self.assertEqual(path.stat().st_size, size)

    def test_png_is_reencoded(self):
        path = self.root / "a.png"
        self.image().save(path)
        os.chmod(path, 0o640)
        peekcore.save_transform(str(path), Transform(1))
        with Image.open(path) as saved:
            self.assertEqual(saved.size, (2, 4))
            self.assertEqual(saved.getpixel((1, 0)), (255, 0, 0))
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        self.assertEqual(sorted(os.listdir(self.root)), ["a.png"])

    def test_animation_is_rejected(self):
        path = self.root / "a.gif"
        frames = [Image.new("RGB", (2, 2), color) for color in ("red", "blue")]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=100)
        with Image.open(path) as image:
            self.assertEqual(image.n_frames, 2)
        before = path.read_bytes()
        with self.assertRaisesRegex(PeekError, "不支持"):
            peekcore.save_transform(str(path), Transform(1))
        self.assertEqual(path.read_bytes(), before)

    def test_unreadable_file(self):
        path = self.root / "a.png"
        path.write_bytes(b"not an image")
        with self.assertRaisesRegex(PeekError, "无法读取"):
            peekcore.save_transform(str(path), Transform(1))


if __name__ == "__main__":
    unittest.main()
