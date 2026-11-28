/// 浮窗里显示的预览文字：已定稿的句子加上正在说的这一句（未定稿）。
public struct LivePreview: Sendable {
    /// 已定稿的文字。
    public private(set) var text = ""
    /// 正在说的这一句，每次刷新整体替换。
    public private(set) var tentative = ""

    public init() {}

    /// 追加一段定稿文字，同时清掉未定稿文字。
    public mutating func append(_ segment: String) {
        text = Self.join(text, segment)
        tentative = ""
    }

    /// 替换未定稿文字。
    public mutating func setTentative(_ segment: String) {
        tentative = segment.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// 已定稿加未定稿。
    public var fullText: String { Self.join(text, tentative) }

    /// 浮窗里显示的内容：超过 limit 个字符时只留末尾，开头加“…”。
    public func display(limit: Int = 36) -> String {
        let full = fullText
        guard full.count > limit else { return full }
        return "…" + full.suffix(limit)
    }

    /// 中文直接相连。两段相接处都是英文字母或数字时中间加空格。
    private static func join(_ head: String, _ segment: String) -> String {
        let segment = segment.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !segment.isEmpty else { return head }
        if let last = head.unicodeScalars.last, let first = segment.unicodeScalars.first,
           last.isASCII, !last.properties.isWhitespace,
           first.isASCII, first.properties.isAlphabetic || first.properties.numericType != nil {
            return head + " " + segment
        }
        return head + segment
    }
}
