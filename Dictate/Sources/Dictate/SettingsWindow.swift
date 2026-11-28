import AppKit
import ServiceManagement

/// 设置窗口：替换表、登录时自动启动。
@MainActor
final class SettingsWindowController: NSObject {
    private let settings: Settings
    private let onSaved: () -> Void
    private var window: NSWindow?
    private let replacementsScroll = NSTextView.scrollableTextView()
    private let launchCheckbox = NSButton(checkboxWithTitle: "登录时自动启动", target: nil, action: nil)
    private let messageLabel = NSTextField(labelWithString: "")

    private var replacementsView: NSTextView { replacementsScroll.documentView as! NSTextView }

    init(settings: Settings, onSaved: @escaping () -> Void) {
        self.settings = settings
        self.onSaved = onSaved
    }

    func show() {
        if window == nil { window = makeWindow() }
        // 每次重新打开时读取最新的设置。
        if window?.isVisible != true { load() }
        NSApp.activate()
        window?.makeKeyAndOrderFront(nil)
    }

    private func load() {
        replacementsView.string = settings.loadReplacements()
        launchCheckbox.state = SMAppService.mainApp.status == .enabled ? .on : .off
        messageLabel.stringValue = ""
    }

    @objc private func save() {
        do {
            try settings.saveReplacements(replacementsView.string)
            let service = SMAppService.mainApp
            if launchCheckbox.state == .on, service.status != .enabled { try service.register() }
            if launchCheckbox.state == .off, service.status == .enabled { try service.unregister() }
            messageLabel.stringValue = "已保存"
            onSaved()
        } catch {
            messageLabel.stringValue = "保存失败：\(error.localizedDescription)"
        }
    }

    private func makeWindow() -> NSWindow {
        let textView = replacementsView
        textView.font = .monospacedSystemFont(ofSize: 12, weight: .regular)
        textView.isRichText = false
        // 关掉自动替换，免得“=>”或引号被改掉。
        textView.isAutomaticQuoteSubstitutionEnabled = false
        textView.isAutomaticDashSubstitutionEnabled = false
        textView.isAutomaticTextReplacementEnabled = false
        textView.isAutomaticSpellingCorrectionEnabled = false
        replacementsScroll.borderType = .bezelBorder
        replacementsScroll.widthAnchor.constraint(equalToConstant: 420).isActive = true
        replacementsScroll.heightAnchor.constraint(equalToConstant: 160).isActive = true

        let note = NSTextField(labelWithString: "每行一条：错词 => 对词。按顺序替换，区分大小写。")
        note.textColor = .secondaryLabelColor
        messageLabel.textColor = .secondaryLabelColor
        messageLabel.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let bottom = NSStackView(views: [messageLabel, NSButton(title: "保存", target: self, action: #selector(save))])

        let stack = NSStackView(views: [
            heading("替换表"), note, replacementsScroll,
            launchCheckbox, bottom,
        ])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 10
        stack.edgeInsets = NSEdgeInsets(top: 20, left: 20, bottom: 20, right: 20)
        stack.setCustomSpacing(16, after: replacementsScroll)
        bottom.widthAnchor.constraint(equalTo: replacementsScroll.widthAnchor).isActive = true

        let window = NSWindow(contentRect: .zero, styleMask: [.titled, .closable], backing: .buffered, defer: false)
        window.title = "Dictate 设置"
        window.contentView = stack
        window.setContentSize(stack.fittingSize)
        window.isReleasedWhenClosed = false
        window.center()
        return window
    }

    private func heading(_ text: String) -> NSTextField {
        let label = NSTextField(labelWithString: text)
        label.font = .boldSystemFont(ofSize: NSFont.systemFontSize)
        return label
    }
}
