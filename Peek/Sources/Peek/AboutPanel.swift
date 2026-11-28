import AppKit

/// “关于”窗口：显示版本号、开发者，以及 build-app.sh 写进 Info.plist 的构建时间和 git 提交。
enum AboutPanel {
    static func show() {
        let info = Bundle.main.infoDictionary ?? [:]
        let built = info["LocalBuildDate"] as? String ?? "未知（不是用 build-app.sh 打包的）"
        let commit = info["LocalGitCommit"] as? String ?? "未知"
        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = .center
        let credits = NSAttributedString(string: "开发者：James Jiao（使用 Claude 开发）\n构建时间：\(built)\n提交：\(commit)", attributes: [
            .font: NSFont.systemFont(ofSize: NSFont.smallSystemFontSize),
            .foregroundColor: NSColor.secondaryLabelColor,
            .paragraphStyle: paragraph,
        ])
        NSApp.activate()
        NSApp.orderFrontStandardAboutPanel(options: [.credits: credits])
    }
}
