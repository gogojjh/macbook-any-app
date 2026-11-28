import Foundation

public enum TextNormalizer {
    /// 繁体字形转成简体。
    public static func toSimplified(_ text: String) -> String {
        text.applyingTransform(StringTransform("Hant-Hans"), reverse: false) ?? text
    }

    /// 去掉中文标点前后的空格。识别模型会在“，”“。”后面加空格，例如“啊， 不认识”。
    /// 中文和英文单词之间的空格保留。
    public static func tidySpaces(_ text: String) -> String {
        text.replacingOccurrences(of: "\\s*([，。？！、；：])\\s*", with: "$1", options: .regularExpression)
    }
}
