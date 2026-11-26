#!/usr/bin/env python3
"""Ubuntu 桌面版 Peek：用 GTK4 写的看图和视频窗口，操作与 Mac 版一致。

用法：peek_gtk.py [图片、视频或文件夹]
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Graphene, Gsk, Gtk  # noqa: E402

HERE = Path(__file__).resolve().parent
# 安装后所有文件在同一个目录。在仓库里运行时，共用模块在 ../remote。
sys.path[:0] = [str(HERE), str(HERE.parent / "remote")]

import peekcore  # noqa: E402
import peekremote  # noqa: E402
from peekcore import Metadata, PeekError, Transform  # noqa: E402

# 解码上限：普通图片的长边、动图每帧的长边和帧数。
MAX_IMAGE_SIDE = 8192
MAX_ANIMATION_SIDE = 2048
MAX_FRAMES = 400
# 缩略图按两倍像素生成，高分屏上也清楚。
THUMBNAIL_PIXELS = (192, 152)
THUMB_WIDTH, THUMB_HEIGHT, THUMB_SPACING, STRIP_INSET = 96, 76, 6, 8
STRIP_HEIGHT = THUMB_HEIGHT + 2 * STRIP_INSET
INFO_WIDTH = 240
MIN_MAGNIFICATION, MAX_MAGNIFICATION, ZOOM_STEP = 0.02, 16.0, 1.25
SEEK_SECONDS = 5
DRAG_THRESHOLD = 4

DECODER = ThreadPoolExecutor(max_workers=2, thread_name_prefix="peek-decode")
THUMBNAILER = ThreadPoolExecutor(max_workers=2, thread_name_prefix="peek-thumb")

CSS = f"""
window.peek, .peek-canvas {{ background-color: rgb(31, 31, 31); }}
.peek-panel {{ background-color: rgb(23, 23, 23); }}
listview.peek-strip {{ background: none; padding: {STRIP_INSET}px; }}
listview.peek-strip > row {{ background: none; padding: 0; margin: 0 {THUMB_SPACING // 2}px; outline: none; }}
.peek-thumb {{ border: 2px solid transparent; border-radius: 4px; }}
listview.peek-strip > row:selected .peek-thumb {{ border-color: white; }}
.peek-badge {{ color: white; background-color: rgba(0, 0, 0, 0.55); border-radius: 999px; padding: 6px; }}
.peek-toast {{ color: white; background-color: rgba(0, 0, 0, 0.75); border-radius: 8px; padding: 8px 14px; }}
.peek-info-label {{ color: alpha(white, 0.55); font-size: 12pt; }}
.peek-info-value {{ color: white; font-size: 12pt; }}
.peek-empty {{ color: alpha(white, 0.6); font-size: 14pt; }}
"""


# MARK: 设置


class Settings:
    """缩略图栏、信息面板是否显示和音量，保存在 ~/.config/peek/settings.json。"""

    PATH = Path.home() / ".config" / "peek" / "settings.json"
    DEFAULTS = {"show_thumbnails": True, "show_info": False, "volume": 1.0}

    def __init__(self):
        self.values = dict(self.DEFAULTS)
        try:
            stored = json.loads(self.PATH.read_text())
            self.values.update({key: stored[key] for key in self.DEFAULTS if key in stored})
        except (OSError, ValueError, TypeError):
            pass

    def __getitem__(self, key):
        return self.values[key]

    def __setitem__(self, key, value):
        self.values[key] = value
        try:
            self.PATH.parent.mkdir(parents=True, exist_ok=True)
            self.PATH.write_text(json.dumps(self.values))
        except OSError:
            pass


SETTINGS = Settings()


# MARK: 解码（在后台线程运行）


@dataclass
class Decoded:
    path: str
    frames: List[Tuple[Gdk.Texture, int]]  # （纹理，这一帧显示的毫秒数）
    natural: Tuple[int, int]  # 按 EXIF 方向摆正后的原始尺寸
    metadata: Metadata


def texture_from_pillow(image) -> Gdk.Texture:
    has_alpha = image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info
    image = image.convert("RGBA" if has_alpha else "RGB")
    memory_format = Gdk.MemoryFormat.R8G8B8A8 if has_alpha else Gdk.MemoryFormat.R8G8B8
    width, height = image.size
    data = GLib.Bytes.new(image.tobytes())
    return Gdk.MemoryTexture.new(width, height, memory_format, data, width * (4 if has_alpha else 3))


def decode(path: str) -> Decoded:
    """先用 Pillow，打不开的格式（例如 HEIC）再用 GdkPixbuf。"""
    try:
        return _decode_with_pillow(path)
    except Exception:
        return _decode_with_pixbuf(path)


def _decode_with_pillow(path: str) -> Decoded:
    from PIL import Image, ImageOps

    with Image.open(path) as image:
        metadata = peekcore.read_metadata(image)
        metadata.file_size = os.path.getsize(path)
        frame_count = getattr(image, "n_frames", 1)
        if peekremote.extension(path) in peekremote.ANIMATABLE_EXTENSIONS and frame_count > 1:
            natural = image.size
            frames = []
            for index in range(min(frame_count, MAX_FRAMES)):
                image.seek(index)
                frame = image.convert("RGBA")
                frame.thumbnail((MAX_ANIMATION_SIDE, MAX_ANIMATION_SIDE))
                duration = int(image.info.get("duration") or 0)
                # 与浏览器一致，过短的帧间隔按 100 毫秒处理。
                frames.append((texture_from_pillow(frame), duration if duration >= 20 else 100))
        else:
            oriented = ImageOps.exif_transpose(image)
            natural = oriented.size
            oriented.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
            frames = [(texture_from_pillow(oriented), 0)]
    return Decoded(path, frames, natural, metadata)


def _decode_with_pixbuf(path: str) -> Decoded:
    pixbuf = GdkPixbuf.Pixbuf.new_from_file(path).apply_embedded_orientation()
    natural = (pixbuf.get_width(), pixbuf.get_height())
    longest = max(natural)
    if longest > MAX_IMAGE_SIDE:
        scale = MAX_IMAGE_SIDE / longest
        pixbuf = pixbuf.scale_simple(
            max(1, round(natural[0] * scale)), max(1, round(natural[1] * scale)), GdkPixbuf.InterpType.BILINEAR
        )
    metadata = Metadata(width=natural[0], height=natural[1], file_size=os.path.getsize(path))
    return Decoded(path, [(Gdk.Texture.new_for_pixbuf(pixbuf), 0)], natural, metadata)


def make_thumbnail(path: str) -> Gdk.Texture:
    from PIL import Image, ImageOps

    if peekremote.is_video(path):
        return texture_from_pillow(_video_frame(path))
    try:
        with Image.open(path) as image:
            image.draft("RGB", THUMBNAIL_PIXELS)
            image = ImageOps.exif_transpose(image)
            image.thumbnail(THUMBNAIL_PIXELS)
            return texture_from_pillow(image)
    except Exception:
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, *THUMBNAIL_PIXELS, True)
        return Gdk.Texture.new_for_pixbuf(pixbuf.apply_embedded_orientation())


def _video_frame(path: str):
    """取第 1 秒的画面，视频不到 1 秒时取开头。"""
    from PIL import Image

    for offset in ("1", "0"):
        command = ["ffmpeg", "-v", "error", "-ss", offset, "-i", path, "-frames:v", "1"]
        command += ["-vf", f"scale={THUMBNAIL_PIXELS[0]}:-2", "-f", "image2pipe", "-vcodec", "png", "-"]
        result = subprocess.run(command, capture_output=True, timeout=30)
        if result.stdout:
            image = Image.open(io.BytesIO(result.stdout))
            image.load()
            return image
    raise OSError("无法读取视频画面")


# MARK: 图片画布


class ImageView(Gtk.Widget):
    """显示一张图片，支持缩放、平移、旋转和翻转。magnification 为 None 时适配窗口。"""

    def __init__(self):
        super().__init__()
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.texture: Optional[Gdk.Texture] = None
        self.natural = (0, 0)
        self.transform = Transform()
        self.magnification: Optional[float] = None
        self.pan = [0.0, 0.0]

    def show(self, texture: Optional[Gdk.Texture], natural: Tuple[int, int], transform: Transform) -> None:
        self.texture, self.natural, self.transform = texture, natural, transform
        self.fit()

    def set_texture(self, texture: Gdk.Texture) -> None:
        self.texture = texture
        self.queue_draw()

    def set_transform(self, transform: Transform) -> None:
        self.transform = transform
        self.fit()

    def displayed_size(self) -> Tuple[int, int]:
        width, height = self.natural
        return (height, width) if self.transform.swaps_dimensions else (width, height)

    def fit_scale(self) -> float:
        width, height = self.displayed_size()
        view_width, view_height = self.get_width(), self.get_height()
        if not (width and height and view_width and view_height):
            return 1.0
        return min(view_width / width, view_height / height)

    def scale(self) -> float:
        return self.fit_scale() if self.magnification is None else self.magnification

    def is_pannable(self) -> bool:
        if self.magnification is None or not self.texture:
            return False
        width, height = self.displayed_size()
        return width * self.magnification > self.get_width() + 0.5 or height * self.magnification > self.get_height() + 0.5

    def fit(self) -> None:
        self.magnification = None
        self.pan = [0.0, 0.0]
        self.queue_draw()

    def zoom(self, magnification: float, anchor: Tuple[float, float] = (0.0, 0.0)) -> None:
        """缩放到 magnification，anchor（相对画布中心）下的那一点保持不动。"""
        old = self.scale()
        new = min(max(magnification, MIN_MAGNIFICATION), MAX_MAGNIFICATION)
        self.pan = [anchor[i] - (anchor[i] - self.pan[i]) * new / old for i in (0, 1)]
        self.magnification = new
        self.clamp_pan()
        self.queue_draw()

    def clamp_pan(self) -> None:
        width, height = self.displayed_size()
        scale = self.scale()
        limits = (max(0.0, (width * scale - self.get_width()) / 2), max(0.0, (height * scale - self.get_height()) / 2))
        self.pan = [min(max(self.pan[i], -limits[i]), limits[i]) for i in (0, 1)]

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        if not self.texture or not all(self.natural):
            return
        self.clamp_pan()
        scale = self.scale()
        width, height = self.natural[0] * scale, self.natural[1] * scale
        center = Graphene.Point().init(
            round(self.get_width() / 2 + self.pan[0]), round(self.get_height() / 2 + self.pan[1])
        )
        # 屏幕上一个物理像素对应多少个纹理像素以外的放大倍数。
        density = width * self.get_scale_factor() / self.texture.get_width()
        if density < 1:
            texture_filter = Gsk.ScalingFilter.TRILINEAR
        elif self.magnification is not None and density > 1:
            texture_filter = Gsk.ScalingFilter.NEAREST
        else:
            texture_filter = Gsk.ScalingFilter.LINEAR
        snapshot.save()
        snapshot.translate(center)
        if self.transform.quarter_turns:
            snapshot.rotate(90 * self.transform.quarter_turns)
        if self.transform.mirrored:
            snapshot.scale(-1, 1)
        bounds = Graphene.Rect().init(-width / 2, -height / 2, width, height)
        snapshot.append_scaled_texture(self.texture, texture_filter, bounds)
        snapshot.restore()


# MARK: 缩略图


class Thumbnails:
    """按需在后台生成缩略图，生成好后调用 on_ready(路径)。"""

    def __init__(self, on_ready: Callable[[str], None]):
        self.on_ready = on_ready
        self.textures = {}
        self.pending = set()

    def get(self, path: str) -> Optional[Gdk.Texture]:
        if path in self.textures:
            return self.textures[path]
        if path not in self.pending:
            self.pending.add(path)
            future = THUMBNAILER.submit(make_thumbnail, path)
            future.add_done_callback(lambda done: GLib.idle_add(self._finished, path, done))
        return None

    def _finished(self, path: str, future) -> bool:
        self.pending.discard(path)
        try:
            self.textures[path] = future.result()
        except Exception:
            self.textures[path] = None
        self.on_ready(path)
        return GLib.SOURCE_REMOVE

    def forget(self, path: str) -> None:
        self.textures.pop(path, None)

    def move(self, old: str, new: str) -> None:
        if old in self.textures:
            self.textures[new] = self.textures.pop(old)


# MARK: 窗口


class PeekWindow(Gtk.ApplicationWindow):
    def __init__(self, application: Gtk.Application, path: Optional[str] = None):
        super().__init__(application=application, title="Peek")
        self.set_default_size(1000, 700)
        self.set_size_request(400, 300)
        self.add_css_class("peek")

        self.folder: Optional[peekcore.Folder] = None
        self.transform = Transform()
        self.decoded: Optional[Decoded] = None
        self.cache: OrderedDict = OrderedDict()
        self.decoding = {}
        self.generation = 0
        self.frame_index = 0
        self.animation_source = 0
        self.media: Optional[Gtk.MediaFile] = None
        self.monitor: Optional[Gio.FileMonitor] = None
        self.refresh_source = 0
        self.toast_sources = {}
        self.syncing_strip = False
        self.drag_origin = (0.0, 0.0)
        self.drag_mode = None
        self.thumbnails = Thumbnails(self._thumbnail_ready)
        self.bound_items = {}

        self._build()
        self.connect("close-request", self._on_close)
        if path:
            self.open_path(path)
        else:
            self._show_empty()

    # MARK: 界面

    def _build(self) -> None:
        self.view = ImageView()
        self.video = Gtk.Video()
        self.video.set_hexpand(True)
        self.video.set_vexpand(True)
        empty = Gtk.Label(label="把图片或文件夹拖到这里，或按 Ctrl+O 打开")
        empty.add_css_class("peek-empty")
        self.error_label = Gtk.Label()
        self.error_label.add_css_class("peek-empty")

        self.stack = Gtk.Stack()
        self.stack.add_css_class("peek-canvas")
        for name, child in (("image", self.view), ("video", self.video), ("empty", empty), ("error", self.error_label)):
            self.stack.add_named(child, name)

        canvas = Gtk.Overlay(child=self.stack)
        self.toasts = {}
        for position, align in (("bottom", Gtk.Align.END), ("top", Gtk.Align.START)):
            label = Gtk.Label()
            label.add_css_class("peek-toast")
            revealer = Gtk.Revealer(
                child=label,
                transition_type=Gtk.RevealerTransitionType.CROSSFADE,
                halign=Gtk.Align.CENTER,
                valign=align,
                margin_top=24,
                margin_bottom=24,
                can_target=False,
            )
            canvas.add_overlay(revealer)
            self.toasts[position] = (revealer, label)

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        self.stack.add_controller(drag)
        click = Gtk.GestureClick()
        click.connect("pressed", self._on_pressed)
        self.stack.add_controller(click)

        self.info_grid = Gtk.Grid(column_spacing=10, row_spacing=8, margin_top=14, margin_bottom=14)
        self.info_grid.set_margin_start(12)
        self.info_grid.set_margin_end(12)
        self.info_panel = Gtk.ScrolledWindow(child=self.info_grid, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.info_panel.set_size_request(INFO_WIDTH, -1)
        # 信息行里的标签会向上传递横向扩展，这里固定面板宽度。
        self.info_panel.set_hexpand(False)
        self.info_panel.add_css_class("peek-panel")
        self.info_panel.set_visible(SETTINGS["show_info"])

        self.names = Gtk.StringList()
        self.selection = Gtk.SingleSelection(model=self.names, autoselect=False, can_unselect=False)
        self.selection.connect("notify::selected", self._on_strip_selected)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup_thumbnail)
        factory.connect("bind", self._bind_thumbnail)
        factory.connect("unbind", self._unbind_thumbnail)
        self.strip_list = Gtk.ListView(model=self.selection, factory=factory, orientation=Gtk.Orientation.HORIZONTAL)
        self.strip_list.add_css_class("peek-strip")
        self.strip_list.set_focusable(False)
        self.strip_list.set_can_focus(False)
        wheel = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        wheel.connect("scroll", self._on_strip_scroll)
        self.strip_list.add_controller(wheel)
        self.strip = Gtk.ScrolledWindow(
            child=self.strip_list,
            hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
            vscrollbar_policy=Gtk.PolicyType.NEVER,
        )
        self.strip.set_size_request(-1, STRIP_HEIGHT)
        self.strip.add_css_class("peek-panel")
        self.strip.set_visible(SETTINGS["show_thumbnails"])

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        top.append(canvas)
        top.append(self.info_panel)
        canvas.set_hexpand(True)
        canvas.set_vexpand(True)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.append(top)
        root.append(self.strip)
        self.set_child(root)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self._on_drop)
        self.add_controller(drop)

    # MARK: 打开与切换

    def open_path(self, path: str) -> None:
        try:
            folder = peekcore.Folder(path)
        except PeekError as error:
            self._show_empty()
            self._toast(str(error))
            return
        self.folder = folder
        self._watch(folder.directory)
        self._reload_strip()
        self.show_current()

    def show_current(self) -> None:
        self._stop_media()
        self._stop_animation()
        self.transform = Transform()
        path = self.folder.current_path if self.folder else None
        if path is None:
            self._show_empty()
            return
        self._sync_strip()
        self._update_title()
        if peekremote.is_video(path):
            self._show_video(path)
        else:
            self._show_image(path)
        self._update_info()

    def _show_empty(self) -> None:
        self._stop_media()
        self._stop_animation()
        self.decoded = None
        self.view.show(None, (0, 0), Transform())
        self.stack.set_visible_child_name("empty")
        self.set_title("Peek")
        self._update_info()

    def _show_image(self, path: str) -> None:
        self.generation += 1
        generation = self.generation

        def finished(result) -> None:
            if generation != self.generation:
                return
            if isinstance(result, Decoded):
                self._display(result)
            else:
                self.decoded = None
                self.error_label.set_text(f"无法打开 {os.path.basename(path)}")
                self.stack.set_visible_child_name("error")
                self._update_info()
            for neighbor in self.folder.neighbors() if self.folder else []:
                if not peekremote.is_video(neighbor):
                    self._decode(neighbor)

        # 新图解码完成之前继续显示上一张，避免闪烁。
        if self.stack.get_visible_child_name() != "image":
            self.view.show(None, (0, 0), Transform())
            self.stack.set_visible_child_name("image")
        self._decode(path, finished)

    def _display(self, decoded: Decoded) -> None:
        self.decoded = decoded
        self.view.show(decoded.frames[0][0], decoded.natural, self.transform)
        self.stack.set_visible_child_name("image")
        self._update_info()
        if len(decoded.frames) > 1:
            self.frame_index = 0
            self.animation_source = GLib.timeout_add(decoded.frames[0][1], self._next_frame)

    def _decode(self, path: str, callback: Optional[Callable] = None) -> None:
        """在后台解码，结果按（路径，修改时间，大小）缓存最近的三张。"""
        try:
            stat = os.stat(path)
        except OSError as error:
            if callback:
                callback(error)
            return
        key = (path, stat.st_mtime_ns, stat.st_size)
        if key in self.cache:
            self.cache.move_to_end(key)
            if callback:
                callback(self.cache[key])
            return
        waiting = self.decoding.get(key)
        if waiting is None:
            waiting = self.decoding[key] = []
            future = DECODER.submit(decode, path)
            future.add_done_callback(lambda done: GLib.idle_add(self._decoded, key, done))
        if callback:
            waiting.append(callback)

    def _decoded(self, key, future) -> bool:
        callbacks = self.decoding.pop(key, [])
        try:
            result = future.result()
        except Exception as error:
            result = error
        else:
            self.cache[key] = result
            while len(self.cache) > 3:
                self.cache.popitem(last=False)
        for callback in callbacks:
            callback(result)
        return GLib.SOURCE_REMOVE

    def _next_frame(self) -> bool:
        frames = self.decoded.frames
        self.frame_index = (self.frame_index + 1) % len(frames)
        texture, duration = frames[self.frame_index]
        self.view.set_texture(texture)
        self.animation_source = GLib.timeout_add(duration, self._next_frame)
        return GLib.SOURCE_REMOVE

    def _stop_animation(self) -> None:
        if self.animation_source:
            GLib.source_remove(self.animation_source)
            self.animation_source = 0

    def _show_video(self, path: str) -> None:
        self.generation += 1
        self.decoded = None
        media = Gtk.MediaFile.new_for_filename(path)
        media.set_volume(SETTINGS["volume"])
        media.connect("notify::prepared", lambda *_: self._update_info())
        media.connect("notify::error", self._on_media_error)
        self.media = media
        self.video.set_media_stream(media)
        self.stack.set_visible_child_name("video")
        media.play()

    def _on_media_error(self, media, _spec) -> None:
        if media is self.media and media.get_error():
            self.error_label.set_text(f"无法播放：{media.get_error().message}")
            self.stack.set_visible_child_name("error")

    def _stop_media(self) -> None:
        if self.media:
            self.media.pause()
            self.video.set_media_stream(None)
            self.media.clear()
            self.media = None

    def _is_image(self) -> bool:
        return self.decoded is not None and self.stack.get_visible_child_name() == "image"

    def _update_title(self) -> None:
        if not self.folder or self.folder.current is None:
            self.set_title("Peek")
            return
        edited = "" if self.transform.is_identity else "*"
        self.set_title(edited + self.folder.title)

    # MARK: 文件夹变化

    def _watch(self, directory: str) -> None:
        if self.monitor:
            self.monitor.cancel()
        self.monitor = Gio.File.new_for_path(directory).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.monitor.connect("changed", self._on_folder_changed)

    def _on_folder_changed(self, *_) -> None:
        if self.refresh_source:
            GLib.source_remove(self.refresh_source)
        self.refresh_source = GLib.timeout_add(300, self._refresh_folder)

    def _refresh_folder(self) -> bool:
        """文件夹有变化时更新列表。当前文件还在就不打断它（包括正在播放的视频）。"""
        self.refresh_source = 0
        if not self.folder:
            return GLib.SOURCE_REMOVE
        before, current = list(self.folder.files), self.folder.current
        self.folder.refresh()
        if self.folder.files == before:
            return GLib.SOURCE_REMOVE
        for name in set(before) - set(self.folder.files):
            self.thumbnails.forget(os.path.join(self.folder.directory, name))
        self._reload_strip()
        if not self.folder.files:
            self._show_empty()
        elif self.folder.current != current:
            self.show_current()
        else:
            self._update_title()
            self._sync_strip()
        return GLib.SOURCE_REMOVE

    # MARK: 缩略图栏

    def _reload_strip(self) -> None:
        self.syncing_strip = True
        self.names.splice(0, self.names.get_n_items(), self.folder.files if self.folder else [])
        self.syncing_strip = False

    def _sync_strip(self) -> None:
        if not self.folder:
            return
        self.syncing_strip = True
        self.selection.set_selected(self.folder.index)
        self.syncing_strip = False
        GLib.idle_add(self._center_strip)

    def _center_strip(self) -> bool:
        """让选中的缩略图位于缩略图栏中间。"""
        if self.folder and self.strip.get_visible():
            adjustment = self.strip.get_hadjustment()
            item = THUMB_WIDTH + THUMB_SPACING
            target = STRIP_INSET + self.folder.index * item + item / 2 - adjustment.get_page_size() / 2
            upper = adjustment.get_upper() - adjustment.get_page_size()
            adjustment.set_value(min(max(target, adjustment.get_lower()), max(upper, 0)))
        return GLib.SOURCE_REMOVE

    def _on_strip_selected(self, selection, _spec) -> None:
        if self.syncing_strip or not self.folder:
            return
        index = selection.get_selected()
        if index != Gtk.INVALID_LIST_POSITION and index != self.folder.index and self.folder.select(index):
            self.show_current()

    def _on_strip_scroll(self, controller, dx, dy) -> bool:
        adjustment = self.strip.get_hadjustment()
        step = 60 if controller.get_unit() == Gdk.ScrollUnit.WHEEL else 1
        adjustment.set_value(adjustment.get_value() + (dy or dx) * step)
        return True

    def _setup_thumbnail(self, _factory, item: Gtk.ListItem) -> None:
        picture = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True)
        badge = Gtk.Image(icon_name="media-playback-start-symbolic", halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        badge.add_css_class("peek-badge")
        frame = Gtk.Overlay(child=picture)
        frame.add_overlay(badge)
        frame.add_css_class("peek-thumb")
        frame.set_size_request(THUMB_WIDTH, THUMB_HEIGHT)
        item.set_child(frame)
        item.set_focusable(False)

    def _bind_thumbnail(self, _factory, item: Gtk.ListItem) -> None:
        name = item.get_item().get_string()
        path = os.path.join(self.folder.directory, name)
        frame = item.get_child()
        frame.set_tooltip_text(name)
        badge = frame.get_last_child()
        badge.set_visible(peekremote.is_video(name))
        self.bound_items[item] = path
        frame.get_child().set_paintable(self.thumbnails.get(path))

    def _unbind_thumbnail(self, _factory, item: Gtk.ListItem) -> None:
        self.bound_items.pop(item, None)

    def _thumbnail_ready(self, path: str) -> None:
        for item, bound in list(self.bound_items.items()):
            if bound == path:
                item.get_child().get_child().set_paintable(self.thumbnails.textures.get(path))

    def _refresh_thumbnail(self, path: str) -> None:
        self.thumbnails.forget(path)
        for item, bound in list(self.bound_items.items()):
            if bound == path:
                item.get_child().get_child().set_paintable(self.thumbnails.get(path))

    # MARK: 信息面板

    def _update_info(self) -> None:
        child = self.info_grid.get_first_child()
        while child:
            following = child.get_next_sibling()
            self.info_grid.remove(child)
            child = following
        path = self.folder.current_path if self.folder else None
        if path is None:
            return
        if self.decoded and self.decoded.path == path:
            metadata = self.decoded.metadata
        else:
            metadata = Metadata()
            try:
                metadata.file_size = os.path.getsize(path)
            except OSError:
                pass
            if self.media and self.media.is_prepared():
                width, height = self.media.get_intrinsic_width(), self.media.get_intrinsic_height()
                if width > 0 and height > 0:
                    metadata.width, metadata.height = width, height
                if self.media.get_duration() > 0:
                    metadata.duration = self.media.get_duration() / 1e6
        for row, (title, value) in enumerate(metadata.rows(os.path.basename(path))):
            label = Gtk.Label(label=title, xalign=1, valign=Gtk.Align.START)
            label.add_css_class("peek-info-label")
            text = Gtk.Label(label=value, xalign=0, wrap=True, hexpand=True, valign=Gtk.Align.START)
            text.set_wrap_mode(2)  # Pango.WrapMode.WORD_CHAR
            text.add_css_class("peek-info-value")
            self.info_grid.attach(label, 0, row, 1, 1)
            self.info_grid.attach(text, 1, row, 1, 1)

    # MARK: 提示

    def _toast(self, text: str, top: bool = False) -> None:
        position = "top" if top else "bottom"
        revealer, label = self.toasts[position]
        label.set_text(text)
        revealer.set_reveal_child(True)
        if self.toast_sources.get(position):
            GLib.source_remove(self.toast_sources[position])

        def hide() -> bool:
            revealer.set_reveal_child(False)
            self.toast_sources[position] = 0
            return GLib.SOURCE_REMOVE

        self.toast_sources[position] = GLib.timeout_add(2000, hide)

    # MARK: 鼠标

    def _on_drag_begin(self, gesture, x, y) -> None:
        self.drag_mode = "pan" if self._is_image() and self.view.is_pannable() else "move"
        self.drag_origin = (x, y, *self.view.pan)

    def _on_drag_update(self, gesture, dx, dy) -> None:
        x, y, pan_x, pan_y = self.drag_origin
        if self.drag_mode == "pan":
            self.view.pan = [pan_x + dx, pan_y + dy]
            self.view.queue_draw()
        elif self.drag_mode == "move" and (dx * dx + dy * dy) ** 0.5 > DRAG_THRESHOLD:
            # 图片不比窗口大，或者在视频上：拖动移动窗口。
            self.drag_mode = None
            native = self.stack.get_native()
            ok, point = self.stack.compute_point(native, Graphene.Point().init(x + dx, y + dy))
            if ok:
                offset_x, offset_y = native.get_surface_transform()
                native.get_surface().begin_move(
                    gesture.get_device(),
                    gesture.get_current_button(),
                    point.x + offset_x,
                    point.y + offset_y,
                    gesture.get_current_event_time(),
                )
            gesture.reset()

    def _on_pressed(self, _gesture, presses, x, y) -> None:
        if presses == 2 and self._is_image():
            if self.view.magnification is None:
                self.view.zoom(1.0, (x - self.view.get_width() / 2, y - self.view.get_height() / 2))
            else:
                self.view.fit()

    def _on_drop(self, _target, value, _x, _y) -> bool:
        files = value.get_files()
        if files and files[0].get_path():
            self.open_path(files[0].get_path())
            return True
        return False

    # MARK: 键盘

    def _on_key(self, _controller, keyval, _keycode, state) -> bool:
        control = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        key = Gdk.keyval_to_lower(keyval)
        if control:
            actions = {
                Gdk.KEY_s: self._save,
                Gdk.KEY_r: self._reveal,
                Gdk.KEY_BackSpace: self._trash,
                Gdk.KEY_c: self._copy,
                Gdk.KEY_w: self.close,
                Gdk.KEY_o: self._choose,
            }
            if key in actions:
                actions[key]()
                return True
            return False

        if key in (Gdk.KEY_f,):
            self.unfullscreen() if self.is_fullscreen() else self.fullscreen()
        elif key == Gdk.KEY_Escape and self.is_fullscreen():
            self.unfullscreen()
        elif key == Gdk.KEY_t:
            self._toggle_panel("show_thumbnails", self.strip)
            GLib.idle_add(self._center_strip)
        elif key == Gdk.KEY_i:
            self._toggle_panel("show_info", self.info_panel)
        elif not self.folder or self.folder.current is None:
            return False
        elif key in (Gdk.KEY_Left, Gdk.KEY_Right):
            forward = key == Gdk.KEY_Right
            if shift and self.media:
                self._seek(SEEK_SECONDS if forward else -SEEK_SECONDS)
            elif not shift and (self.folder.next() if forward else self.folder.previous()):
                self.show_current()
        elif key in (Gdk.KEY_Up, Gdk.KEY_Down):
            up = key == Gdk.KEY_Up
            if self.media:
                self._change_volume(0.1 if up else -0.1)
            elif self._is_image():
                self.view.zoom(self.view.scale() * (ZOOM_STEP if up else 1 / ZOOM_STEP))
        elif key == Gdk.KEY_space:
            self._toggle_playback()
        elif key in (Gdk.KEY_0, Gdk.KEY_KP_0) and self._is_image():
            self.view.fit()
        elif key in (Gdk.KEY_1, Gdk.KEY_KP_1) and self._is_image():
            self.view.zoom(1.0)
        elif key == Gdk.KEY_r:
            self._set_transform(
                self.transform.rotated_counterclockwise() if shift else self.transform.rotated_clockwise()
            )
        elif key == Gdk.KEY_h:
            self._set_transform(self.transform.flipped_horizontally())
        elif key == Gdk.KEY_v:
            self._set_transform(self.transform.flipped_vertically())
        elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._rename()
        else:
            return False
        return True

    def _toggle_panel(self, setting: str, widget: Gtk.Widget) -> None:
        SETTINGS[setting] = not SETTINGS[setting]
        widget.set_visible(SETTINGS[setting])

    # MARK: 视频

    def _seek(self, seconds: int) -> None:
        media = self.media
        if not media or not media.is_seekable():
            return
        target = max(0, media.get_timestamp() + seconds * 1_000_000)
        if media.get_duration() > 0:
            target = min(target, media.get_duration())
        media.seek(int(target))
        direction = "快进" if seconds > 0 else "快退"
        self._toast(f"{direction} {abs(seconds)} 秒  {peekcore.format_duration(target / 1e6)}", top=True)

    def _change_volume(self, delta: float) -> None:
        volume = round(min(max(self.media.get_volume() + delta, 0.0), 1.0), 2)
        self.media.set_volume(volume)
        SETTINGS["volume"] = volume
        self._toast(f"音量 {round(volume * 100)}%", top=True)

    def _toggle_playback(self) -> None:
        if not self.media:
            return
        if self.media.get_ended():
            self.media.seek(0)
            self.media.play()
        else:
            self.media.set_playing(not self.media.get_playing())

    # MARK: 旋转、翻转与保存

    def _set_transform(self, transform: Transform) -> None:
        if not self._is_image():
            return
        self.transform = transform
        self.view.set_transform(transform)
        self._update_title()

    def _save(self) -> None:
        if not self._is_image() or self.transform.is_identity:
            return
        path, transform = self.decoded.path, self.transform

        def finished(future) -> bool:
            try:
                future.result()
            except PeekError as error:
                self._toast(str(error))
                return GLib.SOURCE_REMOVE
            if self.folder and self.folder.current_path == path:
                self.transform = Transform()
                self._update_title()
                self._show_image(path)
            self._refresh_thumbnail(path)
            self._toast("已保存")
            return GLib.SOURCE_REMOVE

        DECODER.submit(peekcore.save_transform, path, transform).add_done_callback(
            lambda done: GLib.idle_add(finished, done)
        )

    # MARK: 文件操作

    def _rename(self) -> None:
        old = self.folder.current
        dialog = Gtk.Window(title="重命名", transient_for=self, modal=True, resizable=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(16)
        hint = Gtk.Label(label="输入新的文件名。不写扩展名时保留原来的扩展名。", xalign=0, wrap=True)
        entry = Gtk.Entry(text=old, activates_default=True, width_chars=36)
        error = Gtk.Label(xalign=0)
        error.add_css_class("error")
        cancel = Gtk.Button(label="取消")
        confirm = Gtk.Button(label="重命名")
        confirm.add_css_class("suggested-action")
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        buttons.append(cancel)
        buttons.append(confirm)
        for child in (hint, entry, error, buttons):
            box.append(child)
        dialog.set_child(box)
        dialog.set_default_widget(confirm)

        def submit(*_) -> None:
            if not self.folder or old not in self.folder.files:
                dialog.close()
                return
            try:
                new = self.folder.rename(self.folder.files.index(old), entry.get_text())
            except PeekError as problem:
                error.set_text(str(problem))
                return
            except OSError as problem:
                error.set_text(f"无法重命名：{problem.strerror}")
                return
            dialog.close()
            self._renamed(old, new)

        def on_key(_controller, keyval, _keycode, _state) -> bool:
            if keyval == Gdk.KEY_Escape:
                dialog.close()
                return True
            return False

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", on_key)
        dialog.add_controller(keys)
        cancel.connect("clicked", lambda *_: dialog.close())
        confirm.connect("clicked", submit)
        dialog.present()
        entry.grab_focus()
        base = len(os.path.splitext(old)[0]) if peekremote.is_supported(old) else len(old)
        GLib.idle_add(lambda: entry.select_region(0, base) and False)

    def _renamed(self, old: str, new: str) -> None:
        directory = self.folder.directory
        old_path, new_path = os.path.join(directory, old), os.path.join(directory, new)
        self.thumbnails.move(old_path, new_path)
        if self.decoded and self.decoded.path == old_path:
            self.decoded.path = new_path
        self._reload_strip()
        self._update_title()
        self._sync_strip()
        self._update_info()

    def _trash(self) -> None:
        path = self.folder.current_path if self.folder else None
        if path is None:
            return
        try:
            Gio.File.new_for_path(path).trash(None)
        except GLib.Error as error:
            self._toast(f"无法移到回收站：{error.message}")
            return
        self.thumbnails.forget(path)
        self.folder.remove(self.folder.index)
        self._reload_strip()
        if len(self.folder):
            self.show_current()
        else:
            self._show_empty()

    def _reveal(self) -> None:
        path = self.folder.current_path if self.folder else None
        if path is None:
            return
        uri = Gio.File.new_for_path(path).get_uri()
        directory = Gio.File.new_for_path(os.path.dirname(path)).get_uri()

        def finished(connection, result) -> None:
            try:
                connection.call_finish(result)
            except GLib.Error:
                Gio.AppInfo.launch_default_for_uri(directory, None)

        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            Gio.AppInfo.launch_default_for_uri(directory, None)
            return
        bus.call(
            "org.freedesktop.FileManager1",
            "/org/freedesktop/FileManager1",
            "org.freedesktop.FileManager1",
            "ShowItems",
            GLib.Variant("(ass)", ([uri], "")),
            None,
            Gio.DBusCallFlags.NONE,
            -1,
            None,
            finished,
        )

    def _copy(self) -> None:
        """拷贝文件本身，图片同时拷贝图像，可以粘贴到文件管理器、终端或其他应用。"""
        path = self.folder.current_path if self.folder else None
        if path is None:
            return
        uri = Gio.File.new_for_path(path).get_uri()
        providers = [
            Gdk.ContentProvider.new_for_bytes("text/uri-list", GLib.Bytes.new(f"{uri}\r\n".encode())),
            Gdk.ContentProvider.new_for_bytes("x-special/gnome-copied-files", GLib.Bytes.new(f"copy\n{uri}".encode())),
            Gdk.ContentProvider.new_for_bytes("text/plain;charset=utf-8", GLib.Bytes.new(path.encode())),
        ]
        if self._is_image():
            providers.insert(0, Gdk.ContentProvider.new_for_value(self.decoded.frames[0][0]))
        self.get_clipboard().set_content(Gdk.ContentProvider.new_union(providers))
        self._toast("已拷贝")

    def _choose(self) -> None:
        dialog = Gtk.FileDialog(title="打开")
        image_filter = Gtk.FileFilter(name="图片和视频")
        for extension in sorted(peekremote.EXTENSIONS):
            image_filter.add_suffix(extension)
        dialog.set_default_filter(image_filter)
        if self.folder:
            dialog.set_initial_folder(Gio.File.new_for_path(self.folder.directory))

        def finished(dialog, result) -> None:
            try:
                chosen = dialog.open_finish(result)
            except GLib.Error:
                return
            if chosen and chosen.get_path():
                self.open_path(chosen.get_path())

        dialog.open(self, None, finished)

    def _on_close(self, *_) -> bool:
        self.generation += 1
        self._stop_media()
        self._stop_animation()
        if self.monitor:
            self.monitor.cancel()
        return False


# MARK: 应用


class PeekApplication(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id="local.peek.Peek",
            flags=Gio.ApplicationFlags.HANDLES_OPEN | Gio.ApplicationFlags.NON_UNIQUE,
        )

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def do_activate(self) -> None:
        PeekWindow(self).present()

    def do_open(self, files, _count, _hint) -> None:
        for file in files:
            if file.get_path():
                PeekWindow(self, file.get_path()).present()


def main() -> int:
    status = PeekApplication().run(sys.argv)
    for executor in (DECODER, THUMBNAILER):
        executor.shutdown(wait=False, cancel_futures=True)
    # 不等还在运行的后台解码，直接退出。
    os._exit(status)


if __name__ == "__main__":
    main()
