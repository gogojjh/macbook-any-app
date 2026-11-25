import Foundation
import ImageIO

public struct PixelSize: Equatable, Sendable {
    public var width: Int
    public var height: Int
    public init(width: Int, height: Int) {
        self.width = width
        self.height = height
    }
}

/// 信息面板里的一行。
public struct InfoRow: Equatable, Sendable {
    public let label: String
    public let value: String
    public init(label: String, value: String) {
        self.label = label
        self.value = value
    }
}

/// 从 ImageIO 属性字典中读出的、信息面板需要的字段。
public struct ImageMetadata: Equatable, Sendable {
    public var pixelWidth: Int?
    public var pixelHeight: Int?
    public var orientation: Int
    public var fileSize: Int64?
    public var dateTaken: String?
    public var cameraModel: String?
    public var fNumber: Double?
    public var exposureTime: Double?
    public var iso: Int?
    public var focalLength: Double?

    public init(properties: [String: Any], fileSize: Int64?) {
        let exif = properties[kCGImagePropertyExifDictionary as String] as? [String: Any] ?? [:]
        let tiff = properties[kCGImagePropertyTIFFDictionary as String] as? [String: Any] ?? [:]
        pixelWidth = (properties[kCGImagePropertyPixelWidth as String] as? NSNumber)?.intValue
        pixelHeight = (properties[kCGImagePropertyPixelHeight as String] as? NSNumber)?.intValue
        orientation = (properties[kCGImagePropertyOrientation as String] as? NSNumber)?.intValue ?? 1
        self.fileSize = fileSize
        dateTaken = exif[kCGImagePropertyExifDateTimeOriginal as String] as? String
        cameraModel = (tiff[kCGImagePropertyTIFFModel as String] as? String)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        fNumber = (exif[kCGImagePropertyExifFNumber as String] as? NSNumber)?.doubleValue
        exposureTime = (exif[kCGImagePropertyExifExposureTime as String] as? NSNumber)?.doubleValue
        iso = (exif[kCGImagePropertyExifISOSpeedRatings as String] as? [NSNumber])?.first?.intValue
        focalLength = (exif[kCGImagePropertyExifFocalLength as String] as? NSNumber)?.doubleValue
    }

    /// 读取文件属性。文件无法解析时返回 nil。
    public static func read(from url: URL) -> ImageMetadata? {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [String: Any]
        else { return nil }
        let size = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize).map(Int64.init)
        return ImageMetadata(properties: properties, fileSize: size)
    }

    /// 按 EXIF 方向校正后的显示尺寸（方向 5–8 时宽高互换）。
    public var displayPixelSize: PixelSize? {
        guard let pixelWidth, let pixelHeight else { return nil }
        return orientation >= 5 && orientation <= 8
            ? PixelSize(width: pixelHeight, height: pixelWidth)
            : PixelSize(width: pixelWidth, height: pixelHeight)
    }

    /// 信息面板的各行。缺失的字段不显示。
    public func displayRows(fileName: String) -> [InfoRow] {
        var rows = [InfoRow(label: "文件名", value: fileName)]
        if let size = displayPixelSize { rows.append(InfoRow(label: "尺寸", value: "\(size.width) × \(size.height)")) }
        if let fileSize { rows.append(InfoRow(label: "文件大小", value: Self.formatFileSize(fileSize))) }
        if let dateTaken { rows.append(InfoRow(label: "拍摄时间", value: Self.formatDate(dateTaken))) }
        if let cameraModel, !cameraModel.isEmpty { rows.append(InfoRow(label: "相机", value: cameraModel)) }
        if let fNumber { rows.append(InfoRow(label: "光圈", value: String(format: "f/%g", fNumber))) }
        if let exposureTime { rows.append(InfoRow(label: "快门", value: Self.formatExposure(exposureTime))) }
        if let iso { rows.append(InfoRow(label: "ISO", value: "\(iso)")) }
        if let focalLength { rows.append(InfoRow(label: "焦距", value: String(format: "%g mm", focalLength))) }
        return rows
    }

    /// 与访达一致，按 1000 进位。
    public static func formatFileSize(_ bytes: Int64) -> String {
        let value = Double(bytes)
        switch value {
        case ..<1_000: return "\(bytes) B"
        case ..<1_000_000: return String(format: "%.1f KB", value / 1_000)
        case ..<1_000_000_000: return String(format: "%.1f MB", value / 1_000_000)
        default: return String(format: "%.1f GB", value / 1_000_000_000)
        }
    }

    /// "2024:05:01 12:30:45" → "2024-05-01 12:30"。格式不符时原样返回。
    public static func formatDate(_ exifDate: String) -> String {
        let parts = exifDate.split(separator: " ")
        guard parts.count == 2 else { return exifDate }
        let date = parts[0].replacingOccurrences(of: ":", with: "-")
        let time = parts[1].split(separator: ":").prefix(2).joined(separator: ":")
        return "\(date) \(time)"
    }

    /// 0.004 → "1/250 s"，2 → "2 s"。
    public static func formatExposure(_ seconds: Double) -> String {
        if seconds >= 1 || seconds <= 0 { return String(format: "%g s", seconds) }
        return "1/\(Int((1 / seconds).rounded())) s"
    }
}
