import Foundation
import UniformTypeIdentifiers

/// Peek 能打开的图片和视频格式。
public enum SupportedTypes {
    /// 图片扩展名，统一用小写比较。
    public static let imageExtensions: Set<String> = [
        "jpg", "jpeg", "png", "heic", "heif", "webp", "tif", "tiff", "bmp", "gif",
    ]

    /// 系统播放器能直接解码的视频扩展名。
    public static let videoExtensions: Set<String> = ["mp4", "mov", "m4v"]

    /// 可能是动图的格式。
    public static let animatableExtensions: Set<String> = ["gif", "png", "webp"]

    public static let extensions = imageExtensions.union(videoExtensions)

    /// 可以只改写 EXIF 方向标记、不重新压缩像素的格式。
    public static let losslessOrientationExtensions: Set<String> = [
        "jpg", "jpeg", "heic", "heif", "tif", "tiff",
    ]

    /// 打开面板里允许选择的类型。
    public static let contentTypes: [UTType] = [
        .jpeg, .png, .heic, .heif, .webP, .tiff, .bmp, .gif,
        .mpeg4Movie, .quickTimeMovie, UTType("com.apple.m4v-video"), .folder,
    ].compactMap { $0 }

    public static func isSupported(_ url: URL) -> Bool {
        extensions.contains(url.pathExtension.lowercased())
    }

    public static func isVideo(_ url: URL) -> Bool {
        videoExtensions.contains(url.pathExtension.lowercased())
    }

    public static func mayBeAnimated(_ url: URL) -> Bool {
        animatableExtensions.contains(url.pathExtension.lowercased())
    }

    public static func supportsLosslessOrientation(_ url: URL) -> Bool {
        losslessOrientationExtensions.contains(url.pathExtension.lowercased())
    }
}
