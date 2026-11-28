import Testing
@testable import DictateCore

struct TextPipelineTests {
    let table = ReplacementTable(rules: [.init(from: "骄浩", to: "焦浩")])

    @Test func simplifiesTidiesReplacesAndTrims() {
        #expect(TextPipeline(replacements: table).process(" 骄浩說， 明天見 ") == "焦浩说，明天见")
    }

    @Test func convertsNumbersBeforeReplacing() {
        let pipeline = TextPipeline(replacements: ReplacementTable(rules: [.init(from: "3点", to: "三点")]))
        #expect(pipeline.process("下午三點， 開兩個小時的會。") == "下午三点，开两个小时的会。")
        #expect(TextPipeline().process("一共有一千二百三十四個用戶。") == "一共有1234个用户。")
    }

    @Test func punctuationOnlyBecomesEmpty() {
        #expect(TextPipeline().process(" 。？ ") == "")
    }

    @Test func emptyText() {
        #expect(TextPipeline().process("  ") == "")
    }
}
