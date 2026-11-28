import Foundation

/// 替换表：每行一条“错词 => 对词”，识别后按顺序逐条替换，区分大小写。
public struct ReplacementTable: Sendable, Equatable {
    public struct Rule: Sendable, Equatable {
        public let from: String
        public let to: String

        public init(from: String, to: String) {
            self.from = from
            self.to = to
        }
    }

    public let rules: [Rule]

    public init(rules: [Rule] = []) {
        self.rules = rules
    }

    /// 解析文本。没有“=>”或“=>”左边为空的行会被跳过，右边可以为空（表示删除）。
    public init(parsing text: String) {
        rules = text.split(whereSeparator: \.isNewline).compactMap { line in
            guard let arrow = line.range(of: "=>") else { return nil }
            let from = line[..<arrow.lowerBound].trimmingCharacters(in: .whitespaces)
            let to = line[arrow.upperBound...].trimmingCharacters(in: .whitespaces)
            return from.isEmpty ? nil : Rule(from: from, to: to)
        }
    }

    public func apply(to text: String) -> String {
        rules.reduce(text) { $0.replacingOccurrences(of: $1.from, with: $1.to) }
    }
}
