/// 把识别结果里的中文数字转成阿拉伯数字。
///
/// 只转明显是数的写法：带单位的多字数（一千二百三十四 → 1234）、三位以上逐位读的数（二零二六 → 2026）、
/// 小数、百分数，以及时间和日期里的单字数（九点、三月八日）。
/// “一个”“第一次”“十分”“万一”这类词，以及“三四十”“十七八”这类约数保持原样。
public enum ChineseNumbers {
    static let digits: [Character: Int] = [
        "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
    ]
    static let units: [Character: Int] = ["十": 10, "百": 100, "千": 1000, "万": 10_000, "亿": 100_000_000]

    public static func convert(_ text: String) -> String {
        let chars = Array(text)
        var out = ""
        var i = 0
        while i < chars.count {
            guard let end = runEnd(chars, from: i) else {
                out.append(chars[i])
                i += 1
                continue
            }
            let run = Array(chars[i..<end])
            let percent = out.hasSuffix("百分之")
            var converted: String?
            var next = end
            // “第”后面是序数，保持汉字。
            let ordinal = i > 0 && chars[i - 1] == "第"
            if !ordinal, let (number, plain) = numberString(run) {
                if plain, let (fraction, after) = decimalFraction(chars, from: end) {
                    converted = number + "." + fraction
                    next = after
                } else if percent || standsAlone(run) || inTimeOrDate(chars, run: i..<end, out: out) {
                    converted = number
                }
            }
            if let converted {
                if percent { out.removeLast(3) }
                out += percent ? converted + "%" : converted
            } else {
                out.append(contentsOf: run)
            }
            i = next
        }
        return out
    }

    /// 从 start 开始的一串数字字符的结束位置。不以“十”以外的单位开头，这样“万一”“千万”“百分百”不会被当成数。
    /// “两”在开头时后面要跟数字或百、千、万、亿，否则单独成串（两个、两点）。
    /// 在中间时，前面是数字（一两千、三两天，约数整体保留），或前面是单位、后面是百、千、万、亿（一千两百）。
    static func runEnd(_ chars: [Character], from start: Int) -> Int? {
        let first = chars[start]
        guard digits[first] != nil || first == "十" else { return nil }
        if first == "两" {
            guard start + 1 < chars.count, digits[chars[start + 1]] != nil || "百千万亿".contains(chars[start + 1])
            else { return start + 1 }
        }
        var end = start + 1
        while end < chars.count, digits[chars[end]] != nil || units[chars[end]] != nil {
            if chars[end] == "两", digits[chars[end - 1]] == nil,
               end + 1 >= chars.count || !"百千万亿".contains(chars[end + 1]) {
                break
            }
            end += 1
        }
        return end
    }

    /// 带单位的至少两个字，或不带单位的至少三个字，单独就能确定是数。
    static func standsAlone(_ run: [Character]) -> Bool {
        run.contains { units[$0] != nil } ? run.count >= 2 : run.count >= 3
    }

    /// 转换后的文字。plain 为 false 表示保留了末尾的“万”或“亿”（三千万 → 3000万），不能再接小数。
    /// 不合规则的写法（三四十、十七八）返回 nil。
    static func numberString(_ run: [Character]) -> (text: String, plain: Bool)? {
        guard run.contains(where: { units[$0] != nil }) else {
            return (run.map { String(digits[$0]!) }.joined(), true)
        }
        if run.count >= 2, let last = run.last, last == "万" || last == "亿",
           run.filter({ $0 == "万" || $0 == "亿" }).count == 1 {
            guard let value = parse(Array(run.dropLast())) else { return nil }
            return ("\(value)\(last)", false)
        }
        guard let value = parse(run) else { return nil }
        return ("\(value)", true)
    }

    /// “点”后面的逐位数字。后面接万、亿时连单位一起返回（一点五亿 → 1.5亿）。
    /// 后面接分、刻、秒、点或其他单位时是时间或别的用法（十点零五分、一点一点），不算小数。
    static func decimalFraction(_ chars: [Character], from start: Int) -> (String, Int)? {
        guard start < chars.count, chars[start] == "点" else { return nil }
        var end = start + 1
        var fraction = ""
        while end < chars.count, chars[end] != "两", let digit = digits[chars[end]] {
            fraction += String(digit)
            end += 1
        }
        guard !fraction.isEmpty else { return nil }
        if end < chars.count, "万亿".contains(chars[end]) { return (fraction + String(chars[end]), end + 1) }
        if end < chars.count, units[chars[end]] != nil || "两分刻秒点".contains(chars[end]) { return nil }
        return (fraction, end)
    }

    /// 单字或两字的数，只在时间和日期里转：九点、三月、月后的八号，以及“9点”后面的“零五分”“十分”。
    static func inTimeOrDate(_ chars: [Character], run: Range<Int>, out: String) -> Bool {
        let next: Character? = run.upperBound < chars.count ? chars[run.upperBound] : nil
        let previous: Character? = run.lowerBound > 0 ? chars[run.lowerBound - 1] : nil
        if next == "分", previous == "点", out.dropLast().last?.isASCII == true, out.dropLast().last?.isNumber == true {
            return true
        }
        guard run.count == 1 else { return false }
        let char = chars[run.lowerBound]
        // 序数保持汉字：第三点。
        guard char != "零", previous != "第" else { return false }
        switch next {
        case "月":
            return true
        case "号", "日":
            return previous == "月"
        case "点":
            // “一点”“两点”常是“一点儿”的意思，后面跟着半、钟或分钟数时才是时间。
            return char == "一" || char == "两" ? isClockTime(chars, from: run.upperBound + 1) : true
        default:
            return false
        }
    }

    static func isClockTime(_ chars: [Character], from start: Int) -> Bool {
        guard start < chars.count else { return false }
        if chars[start] == "半" || chars[start] == "钟" { return true }
        var end = start
        while end < chars.count, digits[chars[end]] != nil || units[chars[end]] != nil { end += 1 }
        guard end > start else { return false }
        if chars[start..<end].contains(where: { units[$0] != nil }) { return true }
        return end < chars.count && "分刻".contains(chars[end])
    }

    /// 按“亿”“万”分段解析带单位的数。
    static func parse(_ chars: [Character]) -> Int? {
        parse(chars, levels: [("亿", 100_000_000), ("万", 10_000)])
    }

    private static func parse(_ chars: [Character], levels: ArraySlice<(Character, Int)>) -> Int? {
        guard let (mark, scale) = levels.first else { return parseSection(chars) }
        guard let index = chars.firstIndex(of: mark) else { return parse(chars, levels: levels.dropFirst()) }
        let left = Array(chars[..<index])
        let right = Array(chars[(index + 1)...])
        guard !left.isEmpty, let high = parse(left, levels: levels.dropFirst()), high > 0 else { return nil }
        if right.isEmpty { return high * scale }
        // 口语省略末尾单位：一万二 = 12000。
        if right.count == 1, let digit = digits[right[0]], digit > 0 { return high * scale + digit * scale / 10 }
        guard !right.contains(mark), let low = parse(right, levels: levels.dropFirst()), low < scale else { return nil }
        return high * scale + low
    }

    /// 一万以内的数：一千零一、二十八、十一、三百五（口语省略末尾单位，= 350）。
    private static func parseSection(_ chars: [Character]) -> Int? {
        var total = 0
        var pending: Int?
        var lastUnit = 10_000
        var afterZero = false
        for char in chars {
            if let digit = digits[char] {
                guard pending == nil else { return nil }
                if digit == 0 {
                    guard !afterZero else { return nil }
                    afterZero = true
                } else {
                    pending = digit
                }
            } else if let unit = units[char], unit < lastUnit {
                let digit = pending ?? (unit == 10 && total == 0 ? 1 : 0)
                guard digit > 0 else { return nil }
                total += digit * unit
                lastUnit = unit
                pending = nil
                afterZero = false
            } else {
                return nil
            }
        }
        if let digit = pending {
            total += afterZero || lastUnit == 10_000 ? digit : digit * lastUnit / 10
        } else if afterZero || total == 0 {
            return nil
        }
        return total
    }
}
