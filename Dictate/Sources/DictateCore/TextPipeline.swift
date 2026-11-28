import Foundation

/// 识别结果的后处理：繁转简 → 去掉中文标点旁的空格 → 中文数字转阿拉伯数字 → 替换表。
public struct TextPipeline: Sendable {
    public var replacements: ReplacementTable

    public init(replacements: ReplacementTable = ReplacementTable()) {
        self.replacements = replacements
    }

    public func process(_ raw: String) -> String {
        let simplified = TextNormalizer.tidySpaces(TextNormalizer.toSimplified(raw))
        let text = replacements.apply(to: ChineseNumbers.convert(simplified))
            .trimmingCharacters(in: .whitespacesAndNewlines)
        // 只剩标点（例如“。”）时当作没有识别出内容。
        return text.unicodeScalars.allSatisfy { Self.ignorable.contains($0) } ? "" : text
    }

    static let ignorable = CharacterSet.punctuationCharacters.union(.whitespacesAndNewlines)
}
