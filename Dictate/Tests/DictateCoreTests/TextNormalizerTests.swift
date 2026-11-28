import Testing
@testable import DictateCore

struct TextNormalizerTests {
    @Test func convertsTraditional() {
        #expect(TextNormalizer.toSimplified("這個問題很簡單，對嗎？") == "这个问题很简单，对吗？")
    }

    @Test func leavesSimplifiedAndEnglishUnchanged() {
        #expect(TextNormalizer.toSimplified("今天开会 at 3 PM.") == "今天开会 at 3 PM.")
    }

    @Test func removesSpacesAroundChinesePunctuation() {
        #expect(TextNormalizer.tidySpaces("这个是频繁的啊， 不认识记下来， frequently 频繁的。")
            == "这个是频繁的啊，不认识记下来，frequently 频繁的。")
        #expect(TextNormalizer.tidySpaces("第一句是个什么时态？ 加了 yes 是一般现代时态。")
            == "第一句是个什么时态？加了 yes 是一般现代时态。")
    }

    @Test func keepsSpacesBetweenChineseAndEnglish() {
        #expect(TextNormalizer.tidySpaces("昨天是 Monday, today is 礼拜二") == "昨天是 Monday, today is 礼拜二")
    }
}
