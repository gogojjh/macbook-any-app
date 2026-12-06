import Testing
@testable import AiEarCore

struct TextJoinerTests {
    @Test func joinsChineseDirectly() {
        #expect(TextJoiner.join("今天天气不错。", "我们出去走走。") == "今天天气不错。我们出去走走。")
    }

    @Test func spaceBetweenEnglishOrDigits() {
        #expect(TextJoiner.join("Hello.", "World") == "Hello. World")
        #expect(TextJoiner.join("World", "2026") == "World 2026")
        #expect(TextJoiner.join("打开", "Safari") == "打开Safari")
    }

    @Test func trimsAndSkipsEmpty() {
        #expect(TextJoiner.join("你好", "  ") == "你好")
        #expect(TextJoiner.join("", " 你好 ") == "你好")
    }

    @Test func joinsList() {
        #expect(TextJoiner.join(["Hello.", "World", "你好"]) == "Hello. World你好")
    }
}
