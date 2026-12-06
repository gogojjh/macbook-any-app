/// 拼接分段识别出的文字：中文直接相连，两段相接处都是英文字母或数字时中间加空格。
public enum TextJoiner {
    public static func join(_ head: String, _ segment: String) -> String {
        let segment = segment.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !segment.isEmpty else { return head }
        if let last = head.unicodeScalars.last, let first = segment.unicodeScalars.first,
           last.isASCII, !last.properties.isWhitespace,
           first.isASCII, first.properties.isAlphabetic || first.properties.numericType != nil {
            return head + " " + segment
        }
        return head + segment
    }

    public static func join(_ segments: [String]) -> String {
        segments.reduce("") { join($0, $1) }
    }
}
