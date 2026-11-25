import Foundation
import UniformTypeIdentifiers

/// Peek 能打开的图片格式。
public enum SupportedTypes {
    /// 按扩展名判断，统一用小写比较。
    public static let extensions: Set<String> = [
        "jpg", "jpeg", "png", "heic", "heif", "webp", "tif", "tiff", "bmp", "gif",
    ]

    /// 可以只改写 EXIF 方向标记、不重新压缩像素的格式。
    public static let losslessOrientationExtensions: Set<String> = [
        "jpg", "jpeg", "heic", "heif", "tif", "tiff",
    ]

    /// 打开面板里允许选择的类型。
    public static let contentTypes: [UTType] = [
        .jpeg, .png, .heic, .heif, .webP, .tiff, .bmp, .gif, .folder,
    ]

    public static func isSupported(_ url: URL) -> Bool {
        extensions.contains(url.pathExtension.lowercased())
    }

    public static func supportsLosslessOrientation(_ url: URL) -> Bool {
        losslessOrientationExtensions.contains(url.pathExtension.lowercased())
    }
}
