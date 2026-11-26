import Foundation

/// 视频在信息面板里显示的内容。时长和画面尺寸由界面层用 AVFoundation 读出后填入。
public struct VideoInfo: Equatable, Sendable {
    public var pixelSize: PixelSize?
    public var duration: Double?
    public var fileSize: Int64?

    public init(pixelSize: PixelSize? = nil, duration: Double? = nil, fileSize: Int64? = nil) {
        self.pixelSize = pixelSize
        self.duration = duration
        self.fileSize = fileSize
    }

    public func displayRows(fileName: String) -> [InfoRow] {
        var rows = [InfoRow(label: "文件名", value: fileName)]
        if let pixelSize { rows.append(InfoRow(label: "尺寸", value: "\(pixelSize.width) × \(pixelSize.height)")) }
        if let duration, duration.isFinite { rows.append(InfoRow(label: "时长", value: Self.formatDuration(duration))) }
        if let fileSize { rows.append(InfoRow(label: "文件大小", value: ImageMetadata.formatFileSize(fileSize))) }
        return rows
    }

    /// 65 → "1:05"，3723 → "1:02:03"。不足 1 秒按 0:00 显示。
    public static func formatDuration(_ seconds: Double) -> String {
        let total = max(0, Int(seconds.rounded()))
        let (hours, minutes, secs) = (total / 3600, total / 60 % 60, total % 60)
        if hours > 0 { return String(format: "%d:%02d:%02d", hours, minutes, secs) }
        return String(format: "%d:%02d", minutes, secs)
    }
}
