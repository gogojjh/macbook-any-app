import Foundation

/// 浮窗预览的文字：逐段追加识别结果，显示时只取末尾一段。
public struct LivePreview: Sendable {
    public private(set) var text = ""

    public init() {}

    /// 追加一段识别结果。新段以英文字母或数字开头、已有文字以非空白的 ASCII 字符结尾时，中间补一个空格。
    public mutating func append(_ segment: String) {
        let segment = segment.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !segment.isEmpty else { return }
        if let last = text.unicodeScalars.last, let first = segment.unicodeScalars.first,
           last.isASCII, !last.properties.isWhitespace,
           first.isASCII, first.properties.isAlphabetic || first.properties.numericType != nil {
            text += " "
        }
        text += segment
    }

    /// 超过 limit 个字符时只保留最后 limit 个，开头加“…”。
    public func display(limit: Int = 36) -> String {
        guard text.count > limit else { return text }
        return "…" + text.suffix(limit)
    }
}
