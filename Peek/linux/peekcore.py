"""Ubuntu 桌面版 Peek 中与界面无关的部分：文件夹列表、旋转翻转、信息面板文字和保存旋转。

与 Mac 版 PeekCore 的 ImageFolder、ImageTransform、ImageMetadata、ImageSaver 对应。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

import peekremote


class PeekError(Exception):
    """带有可以直接显示给用户的中文说明。"""


# MARK: 文件夹


class Folder:
    """一个文件夹里的图片和视频，以及当前看到第几个。"""

    def __init__(self, path: str):
        path = os.path.abspath(path)
        is_directory = os.path.isdir(path)
        self.directory = path if is_directory else os.path.dirname(path)
        self.files: List[str] = peekremote.scan(self.directory)
        if not self.files:
            raise PeekError("这里没有可以打开的图片")
        name = None if is_directory else os.path.basename(path)
        self.index = self.files.index(name) if name in self.files else 0

    def __len__(self) -> int:
        return len(self.files)

    @property
    def current(self) -> Optional[str]:
        return self.files[self.index] if 0 <= self.index < len(self.files) else None

    @property
    def current_path(self) -> Optional[str]:
        name = self.current
        return os.path.join(self.directory, name) if name else None

    @property
    def title(self) -> str:
        name = self.current
        return f"{name}（{self.index + 1} / {len(self.files)}）" if name else "Peek"

    def neighbors(self) -> List[str]:
        return [
            os.path.join(self.directory, self.files[i])
            for i in (self.index - 1, self.index + 1)
            if 0 <= i < len(self.files)
        ]

    def next(self) -> bool:
        if self.index + 1 >= len(self.files):
            return False
        self.index += 1
        return True

    def previous(self) -> bool:
        if self.index <= 0:
            return False
        self.index -= 1
        return True

    def select(self, index: int) -> bool:
        if not 0 <= index < len(self.files):
            return False
        self.index = index
        return True

    def remove(self, index: int) -> None:
        """移除一项。当前项被移除时显示下一个，没有下一个就显示上一个。"""
        if not 0 <= index < len(self.files):
            return
        del self.files[index]
        if index < self.index or self.index >= len(self.files):
            self.index = max(self.index - 1, 0)

    def rename(self, index: int, new_name: str) -> str:
        """在磁盘上重命名，返回新文件名。新名字没有受支持的扩展名时沿用原扩展名。"""
        if not 0 <= index < len(self.files):
            raise PeekError("文件名无效")
        name = new_name.strip()
        if not name or "/" in name or ":" in name or name.startswith("."):
            raise PeekError("文件名无效")
        old = self.files[index]
        if not peekremote.is_supported(name):
            name += os.path.splitext(old)[1]
        if name == old:
            return old
        clashes = any(other != old and other.lower() == name.lower() for other in self.files)
        case_only = name.lower() == old.lower()
        if clashes or (not case_only and os.path.lexists(os.path.join(self.directory, name))):
            raise PeekError("已有同名文件")
        os.rename(os.path.join(self.directory, old), os.path.join(self.directory, name))
        current = name if index == self.index else self.current
        self.files[index] = name
        self.files.sort(key=peekremote.natural_key)
        if current in self.files:
            self.index = self.files.index(current)
        return name

    def refresh(self) -> None:
        """重新扫描。当前文件还在就继续指向它，否则停在最近的位置。"""
        current = self.current
        self.files = peekremote.scan(self.directory)
        if current in self.files:
            self.index = self.files.index(current)
        else:
            self.index = min(self.index, max(len(self.files) - 1, 0))


# MARK: 旋转与翻转


@dataclass(frozen=True)
class Transform:
    """先按需水平镜像，再顺时针旋转 quarter_turns × 90°。八种组合与 EXIF 方向 1–8 一一对应。"""

    quarter_turns: int = 0
    mirrored: bool = False

    def __post_init__(self):
        object.__setattr__(self, "quarter_turns", self.quarter_turns % 4)

    @property
    def is_identity(self) -> bool:
        return self.quarter_turns == 0 and not self.mirrored

    @property
    def swaps_dimensions(self) -> bool:
        return self.quarter_turns % 2 == 1

    def rotated_clockwise(self) -> "Transform":
        return Transform(self.quarter_turns + 1, self.mirrored)

    def rotated_counterclockwise(self) -> "Transform":
        return Transform(self.quarter_turns + 3, self.mirrored)

    def flipped_horizontally(self) -> "Transform":
        """对当前看到的画面做左右翻转。"""
        return Transform(-self.quarter_turns, not self.mirrored)

    def flipped_vertically(self) -> "Transform":
        """对当前看到的画面做上下翻转。"""
        return Transform(2 - self.quarter_turns, not self.mirrored)

    def applied_to(self, base: "Transform") -> "Transform":
        """先做 base，再做 self。"""
        turns = self.quarter_turns + (-base.quarter_turns if self.mirrored else base.quarter_turns)
        return Transform(turns, self.mirrored != base.mirrored)

    @staticmethod
    def from_exif(orientation: int) -> "Transform":
        return EXIF_TABLE.get(orientation, Transform())

    @property
    def exif_orientation(self) -> int:
        return next(key for key, value in EXIF_TABLE.items() if value == self)


EXIF_TABLE = {
    1: Transform(0, False),
    2: Transform(0, True),
    3: Transform(2, False),
    4: Transform(2, True),
    5: Transform(3, True),
    6: Transform(1, False),
    7: Transform(1, True),
    8: Transform(3, False),
}


# MARK: 信息面板


def format_file_size(size: int) -> str:
    """与访达一致，按 1000 进位。"""
    if size < 1000:
        return f"{size} B"
    for limit, unit in ((1e6, "KB"), (1e9, "MB")):
        if size < limit:
            return f"{size / (limit / 1000):.1f} {unit}"
    return f"{size / 1e9:.1f} GB"


def format_date(exif_date: str) -> str:
    """"2024:05:01 12:30:45" → "2024-05-01 12:30"。格式不符时原样返回。"""
    parts = exif_date.strip().split(" ")
    if len(parts) != 2:
        return exif_date
    return parts[0].replace(":", "-") + " " + ":".join(parts[1].split(":")[:2])


def format_exposure(seconds: float) -> str:
    """0.004 → "1/250 s"，2 → "2 s"。"""
    if seconds >= 1 or seconds <= 0:
        return f"{seconds:g} s"
    return f"1/{round(1 / seconds)} s"


def format_duration(seconds: float) -> str:
    """65 → "1:05"，3723 → "1:02:03"。"""
    total = max(0, round(seconds))
    hours, minutes, secs = total // 3600, total // 60 % 60, total % 60
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


@dataclass
class Metadata:
    """信息面板需要的字段。缺失的字段不显示。"""

    width: Optional[int] = None
    height: Optional[int] = None
    file_size: Optional[int] = None
    date_taken: Optional[str] = None
    camera: Optional[str] = None
    f_number: Optional[float] = None
    exposure: Optional[float] = None
    iso: Optional[int] = None
    focal_length: Optional[float] = None
    duration: Optional[float] = None

    def rows(self, name: str) -> List[Tuple[str, str]]:
        rows = [("文件名", name)]
        if self.width and self.height:
            rows.append(("尺寸", f"{self.width} × {self.height}"))
        if self.duration is not None:
            rows.append(("时长", format_duration(self.duration)))
        if self.file_size is not None:
            rows.append(("文件大小", format_file_size(self.file_size)))
        if self.date_taken:
            rows.append(("拍摄时间", format_date(self.date_taken)))
        if self.camera:
            rows.append(("相机", self.camera))
        if self.f_number:
            rows.append(("光圈", f"f/{self.f_number:g}"))
        if self.exposure:
            rows.append(("快门", format_exposure(self.exposure)))
        if self.iso:
            rows.append(("ISO", str(self.iso)))
        if self.focal_length:
            rows.append(("焦距", f"{self.focal_length:g} mm"))
        return rows


def read_metadata(image) -> Metadata:
    """从 Pillow 打开的图片读出尺寸和常用 EXIF。尺寸按 EXIF 方向校正。"""

    def number(value):
        try:
            return float(value)
        except (TypeError, ValueError, ZeroDivisionError):
            return None

    exif = image.getexif()
    width, height = image.size
    if exif.get(0x0112) in (5, 6, 7, 8):
        width, height = height, width
    details = exif.get_ifd(0x8769)
    iso = details.get(0x8827)
    if isinstance(iso, (tuple, list)):
        iso = iso[0] if iso else None
    camera = exif.get(0x0110)
    date = details.get(0x9003) or exif.get(0x0132)
    return Metadata(
        width=width,
        height=height,
        date_taken=str(date).strip("\0 ") if date else None,
        camera=str(camera).strip("\0 ") if camera else None,
        f_number=number(details.get(0x829D)),
        exposure=number(details.get(0x829A)),
        iso=int(iso) if isinstance(iso, int) else None,
        focal_length=number(details.get(0x920A)),
    )


# MARK: 保存旋转和翻转


def save_transform(path: str, transform: Transform) -> None:
    """把旋转和翻转写回原文件。

    JPEG 只改 EXIF 方向，不重新压缩。其他单帧格式按变换后的像素重新编码。
    动图、HEIC 等无法写回的文件会被拒绝。先写入同目录的临时文件，成功后再替换原文件。
    """
    if transform.is_identity:
        return
    from PIL import Image

    try:
        image = Image.open(path)
    except Exception as error:
        raise PeekError("图片无法读取") from error
    with image:
        kind = image.format
        current = Transform.from_exif(image.getexif().get(0x0112, 1))
        combined = transform.applied_to(current)
        if kind == "JPEG":
            with open(path, "rb") as file:
                data = file.read()
            patched = set_jpeg_orientation(data, combined.exif_orientation)
            if patched is not None:
                return _replace(path, lambda temporary: _write_bytes(temporary, patched))
        if kind not in ("JPEG", "PNG", "TIFF", "BMP", "WEBP", "GIF") or getattr(image, "n_frames", 1) > 1:
            raise PeekError("这种格式不支持保存旋转和翻转")
        try:
            pixels = _apply_pixels(image, combined)
        except Exception as error:
            raise PeekError("图片无法读取") from error
        options = {}
        exif = image.getexif()
        if exif:
            exif[0x0112] = 1
            options["exif"] = exif.tobytes()
        if image.info.get("icc_profile"):
            options["icc_profile"] = image.info["icc_profile"]
        if kind == "JPEG":
            from PIL import JpegImagePlugin

            options.update(qtables=image.quantization, subsampling=JpegImagePlugin.get_sampling(image))
        elif kind == "WEBP":
            options.update(quality=95, lossless=bool(image.info.get("lossless")))
        elif kind == "TIFF" and image.info.get("compression"):
            options["compression"] = image.info["compression"]
        _replace(path, lambda temporary: pixels.save(temporary, format=kind, **options))


def _apply_pixels(image, transform: Transform):
    from PIL import Image

    image.load()
    result = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if transform.mirrored else image.copy()
    # Pillow 的 ROTATE_90 是逆时针，顺时针一次对应 ROTATE_270。
    rotations = {1: Image.Transpose.ROTATE_270, 2: Image.Transpose.ROTATE_180, 3: Image.Transpose.ROTATE_90}
    if transform.quarter_turns:
        result = result.transpose(rotations[transform.quarter_turns])
    return result


def _write_bytes(path: str, data: bytes) -> None:
    with open(path, "wb") as file:
        file.write(data)


def _replace(path: str, write) -> None:
    directory, name = os.path.split(path)
    temporary = os.path.join(directory, f".{name}.peek-tmp")
    try:
        write(temporary)
        os.chmod(temporary, os.stat(path).st_mode & 0o7777)
        os.replace(temporary, path)
    except PeekError:
        raise
    except Exception as error:
        raise PeekError("无法写入，可能没有权限") from error
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def set_jpeg_orientation(data: bytes, orientation: int) -> Optional[bytes]:
    """改写 JPEG 的 EXIF 方向，像素数据原样保留。

    有方向标签时就地改写，没有 EXIF 时插入一个只含方向的 EXIF 段。
    EXIF 里没有方向标签或结构异常时返回 None，由调用方改为重新编码。
    """
    if data[:2] != b"\xff\xd8":
        return None
    position = 2
    insert_at = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return None
        marker = data[position + 1]
        if marker == 0xFF:
            position += 1
            continue
        if marker in (0xD9, 0xDA):
            break
        length = int.from_bytes(data[position + 2 : position + 4], "big")
        start, end = position + 4, position + 2 + length
        if end > len(data):
            return None
        if marker == 0xE1 and data[start : start + 6] == b"Exif\0\0":
            return _patch_exif_orientation(data, start + 6, end, orientation)
        if marker == 0xE0:
            # EXIF 段放在 JFIF 段之后。
            insert_at = end
        position = end
    tiff = b"MM\x00\x2a\x00\x00\x00\x08" + b"\x00\x01"
    tiff += b"\x01\x12\x00\x03\x00\x00\x00\x01" + orientation.to_bytes(2, "big") + b"\x00\x00"
    tiff += b"\x00\x00\x00\x00"
    payload = b"Exif\0\0" + tiff
    segment = b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload
    return data[:insert_at] + segment + data[insert_at:]


def _patch_exif_orientation(data: bytes, tiff: int, end: int, orientation: int) -> Optional[bytes]:
    order = {b"II": "little", b"MM": "big"}.get(data[tiff : tiff + 2])
    if order is None:
        return None
    ifd = tiff + int.from_bytes(data[tiff + 4 : tiff + 8], order)
    if ifd + 2 > end:
        return None
    count = int.from_bytes(data[ifd : ifd + 2], order)
    for index in range(count):
        entry = ifd + 2 + 12 * index
        if entry + 12 > end:
            return None
        if int.from_bytes(data[entry : entry + 2], order) != 0x0112:
            continue
        if int.from_bytes(data[entry + 2 : entry + 4], order) != 3:
            return None
        patched = bytearray(data)
        patched[entry + 8 : entry + 10] = orientation.to_bytes(2, order)
        return bytes(patched)
    return None
