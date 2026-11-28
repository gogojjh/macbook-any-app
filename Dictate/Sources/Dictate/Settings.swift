import DictateCore
import Foundation

/// 程序设置：替换表是 Application Support 里的文本文件，可以直接用文本编辑器修改。
@MainActor
final class Settings {
    static let supportDirectory = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/Dictate", isDirectory: true)
    static let replacementsURL = supportDirectory.appendingPathComponent("replacements.txt")

    func loadReplacements() -> String {
        (try? String(contentsOf: Self.replacementsURL, encoding: .utf8)) ?? ""
    }

    func saveReplacements(_ text: String) throws {
        try FileManager.default.createDirectory(at: Self.supportDirectory, withIntermediateDirectories: true)
        try text.write(to: Self.replacementsURL, atomically: true, encoding: .utf8)
    }

    /// 每次识别时新建，替换表的修改马上生效。
    func makePipeline() -> TextPipeline {
        TextPipeline(replacements: ReplacementTable(parsing: loadReplacements()))
    }
}
