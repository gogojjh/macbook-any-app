import Testing
@testable import DictateCore

struct ReplacementTableTests {
    @Test func parsesRulesAndSkipsInvalidLines() {
        let table = ReplacementTable(parsing: """
        骄浩 => 焦浩
          sherpa onnx=>sherpa-onnx

        没有箭头的行
         => 左边为空
        嗯， =>
        a => b => c
        """)
        #expect(table.rules == [
            .init(from: "骄浩", to: "焦浩"),
            .init(from: "sherpa onnx", to: "sherpa-onnx"),
            .init(from: "嗯，", to: ""),
            .init(from: "a", to: "b => c"),
        ])
    }

    @Test func appliesInOrderAndCaseSensitive() {
        let table = ReplacementTable(rules: [
            .init(from: "Swift", to: "SwiftUI"),
            .init(from: "UI", to: "界面"),
        ])
        #expect(table.apply(to: "Swift 和 swift") == "Swift界面 和 swift")
    }

    @Test func emptyTableKeepsText() {
        #expect(ReplacementTable().apply(to: "原文") == "原文")
    }
}
