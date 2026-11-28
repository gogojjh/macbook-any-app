import Testing
@testable import AiEarCore

struct LivePreviewTests {
    @Test func chineseSegmentsJoinDirectly() {
        var preview = LivePreview()
        preview.append("今天天气不错。")
        preview.append("我们出去走走。")
        #expect(preview.text == "今天天气不错。我们出去走走。")
    }

    @Test func englishSegmentsGetSpace() {
        var preview = LivePreview()
        preview.append("Hello.")
        preview.append("World")
        preview.append("2026")
        #expect(preview.text == "Hello. World 2026")
    }

    @Test func noSpaceBetweenChineseAndEnglish() {
        var preview = LivePreview()
        preview.append("打开")
        preview.append("Safari")
        preview.append("浏览器")
        #expect(preview.text == "打开Safari浏览器")
    }

    @Test func emptySegmentIsIgnored() {
        var preview = LivePreview()
        preview.append("你好")
        preview.append("")
        preview.append("  ")
        #expect(preview.text == "你好")
    }

    @Test func displayKeepsTail() {
        var preview = LivePreview()
        preview.append("一二三四五")
        #expect(preview.display(limit: 5) == "一二三四五")
        #expect(preview.display(limit: 3) == "…三四五")
        #expect(LivePreview().display() == "")
    }
}
