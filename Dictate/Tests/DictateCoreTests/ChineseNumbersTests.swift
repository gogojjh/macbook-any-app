import Testing
@testable import DictateCore

struct ChineseNumbersTests {
    @Test(arguments: [
        ("一千二百三十四个", "1234个"),
        ("二十八", "28"),
        ("十一", "11"),
        ("一千零一", "1001"),
        ("一万二", "12000"),
        ("三百五", "350"),
        ("两千五", "2500"),
        ("一万零五", "10005"),
        ("三千万", "3000万"),
        ("两亿", "2亿"),
        ("一千两百块", "1200块"),
        ("三千两百五十", "3250"),
        ("一万两千", "12000"),
        ("两万两千", "22000"),
    ])
    func numbersWithUnits(_ text: String, _ expected: String) {
        #expect(ChineseNumbers.convert(text) == expected)
    }

    @Test(arguments: [
        ("二零二六年", "2026年"),
        ("一三八零零一三八零零", "1380013800"),
    ])
    func digitByDigit(_ text: String, _ expected: String) {
        #expect(ChineseNumbers.convert(text) == expected)
    }

    @Test(arguments: [
        ("九十五点三", "95.3"),
        ("一点五", "1.5"),
        ("两点五", "2.5"),
        ("百分之九十五点三", "95.3%"),
        ("百分之五", "5%"),
        ("一点五亿", "1.5亿"),
        ("三点五万", "3.5万"),
        ("二百分之五", "200分之五"),
    ])
    func decimalsAndPercents(_ text: String, _ expected: String) {
        #expect(ChineseNumbers.convert(text) == expected)
    }

    @Test(arguments: [
        ("早上九点半", "早上9点半"),
        ("十点零五分", "10点05分"),
        ("三点十分", "3点10分"),
        ("两点钟", "2点钟"),
        ("一点二十", "1点20"),
        ("十一月二十八号", "11月28号"),
        ("三月八日", "3月8日"),
    ])
    func timesAndDates(_ text: String, _ expected: String) {
        #expect(ChineseNumbers.convert(text) == expected)
    }

    /// 单个汉字的数和成语、约数都保持原样。
    @Test(arguments: [
        "一个", "三个小时", "第一次", "星期三", "礼拜二", "十分麻烦", "等一下", "统一", "一会儿",
        "三块五毛钱", "万一", "千万", "百分百", "百分之百", "三四十", "十七八岁", "一两个", "一二十",
        "一五一十", "五六个", "一一", "快一点", "一点一点地", "两个百分点", "三号线", "零下",
        "一两千", "两三百人", "三两天", "第三点", "第十一次", "第二十八名",
    ])
    func keepsWords(_ text: String) {
        #expect(ChineseNumbers.convert(text) == text)
    }

    @Test func sentences() {
        #expect(ChineseNumbers.convert("这个版本的准确率是百分之九十五点三，比上一版高了两个百分点。")
            == "这个版本的准确率是95.3%，比上一版高了两个百分点。")
        #expect(ChineseNumbers.convert("二零二六年十一月二十八号第一次测试，有一些问题要看一看。")
            == "2026年11月28号第一次测试，有一些问题要看一看。")
        #expect(ChineseNumbers.convert("万一出错了就十分麻烦，你等一下再说，一会儿见。")
            == "万一出错了就十分麻烦，你等一下再说，一会儿见。")
    }
}
