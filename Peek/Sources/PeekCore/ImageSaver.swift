import Foundation
import ImageIO
import UniformTypeIdentifiers

public enum ImageSaveError: Error, Equatable {
    /// 文件无法解析为图片。
    case unreadable
    /// 系统无法写回这种格式（例如 WebP）。
    case unsupportedFormat
    /// 写入或替换文件失败，原文件保持不变。
    case writeFailed
}

/// 把用户的旋转、翻转写回原文件。
/// 按文件的真实格式（而非扩展名）判断：JPEG、HEIC、TIFF 只改 EXIF 方向，不重新压缩像素。其他单帧格式按变换后的像素重新编码，多帧文件（如动图）会被拒绝以免丢帧。
/// 先写入同目录的临时文件，成功后再原子替换，失败时原文件不受影响。
public enum ImageSaver {
    public static func save(_ transform: ImageTransform, to url: URL) throws {
        if transform.isIdentity { return }
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let type = CGImageSourceGetType(source),
              CGImageSourceGetCount(source) > 0
        else { throw ImageSaveError.unreadable }
        let writable = CGImageDestinationCopyTypeIdentifiers() as? [String] ?? []
        guard writable.contains(type as String) else { throw ImageSaveError.unsupportedFormat }

        let lossless = UTType(type as String).map { t in
            [UTType.jpeg, .heic, .heif, .tiff].contains { t.conforms(to: $0) }
        } ?? false

        // 重新编码只保留第一帧，多帧文件会丢数据，必须在创建任何输出之前拒绝。
        guard lossless || CGImageSourceGetCount(source) == 1 else { throw ImageSaveError.unsupportedFormat }

        let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [String: Any] ?? [:]
        let current = ImageTransform(
            exifOrientation: (properties[kCGImagePropertyOrientation as String] as? NSNumber)?.intValue ?? 1
        )
        let combined = transform.applied(to: current)

        let temp = url.deletingLastPathComponent().appendingPathComponent(".\(url.lastPathComponent).peek-tmp")
        defer { try? FileManager.default.removeItem(at: temp) }
        guard let destination = CGImageDestinationCreateWithURL(temp as CFURL, type, 1, nil) else {
            throw ImageSaveError.writeFailed
        }

        if lossless {
            let options: [String: Any] = [kCGImageDestinationOrientation as String: combined.exifOrientation]
            // CopyImageSource 自己完成写入，之后不能再调用 Finalize。
            guard CGImageDestinationCopyImageSource(destination, source, options as CFDictionary, nil) else {
                throw ImageSaveError.writeFailed
            }
        } else {
            guard let raw = CGImageSourceCreateImageAtIndex(source, 0, nil),
                  let rendered = combined.apply(to: raw)
            else { throw ImageSaveError.unreadable }
            var newProperties = properties
            newProperties[kCGImagePropertyOrientation as String] = 1
            newProperties[kCGImagePropertyPixelWidth as String] = nil
            newProperties[kCGImagePropertyPixelHeight as String] = nil
            CGImageDestinationAddImage(destination, rendered, newProperties as CFDictionary)
            guard CGImageDestinationFinalize(destination) else { throw ImageSaveError.writeFailed }
        }

        do {
            _ = try FileManager.default.replaceItemAt(url, withItemAt: temp)
        } catch {
            throw ImageSaveError.writeFailed
        }
    }
}
