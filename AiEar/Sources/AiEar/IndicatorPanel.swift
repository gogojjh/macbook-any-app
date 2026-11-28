import AppKit

/// 屏幕下方中间的小浮标：录音时显示麦克风和音量条，识别时显示“识别中”，也用来显示提示。
/// 是不抢焦点的面板，光标所在的程序不会失去焦点。
@MainActor
final class IndicatorPanel {
    private let panel: NSPanel
    private let icon = NSImageView()
    private let meter = NSLevelIndicator()
    private let label = NSTextField(labelWithString: "")
    private let stack: NSStackView
    private var hideWork: DispatchWorkItem?

    init() {
        panel = NSPanel(
            contentRect: NSRect(x: 0, y: 0, width: 200, height: 44),
            styleMask: [.nonactivatingPanel, .borderless],
            backing: .buffered,
            defer: true
        )
        panel.level = .statusBar
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.ignoresMouseEvents = true
        panel.hidesOnDeactivate = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]

        let background = NSVisualEffectView()
        background.material = .hudWindow
        background.state = .active
        background.wantsLayer = true
        background.layer?.cornerRadius = 12
        background.layer?.masksToBounds = true
        panel.contentView = background

        icon.symbolConfiguration = .init(pointSize: 16, weight: .medium)
        meter.levelIndicatorStyle = .continuousCapacity
        meter.minValue = 0
        meter.maxValue = 1
        meter.widthAnchor.constraint(equalToConstant: 120).isActive = true
        label.font = .systemFont(ofSize: 13)
        label.textColor = .labelColor

        stack = NSStackView(views: [icon, meter, label])
        stack.orientation = .horizontal
        stack.spacing = 8
        stack.edgeInsets = NSEdgeInsets(top: 12, left: 14, bottom: 12, right: 14)
        stack.translatesAutoresizingMaskIntoConstraints = false
        background.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: background.leadingAnchor),
            stack.trailingAnchor.constraint(equalTo: background.trailingAnchor),
            stack.topAnchor.constraint(equalTo: background.topAnchor),
            stack.bottomAnchor.constraint(equalTo: background.bottomAnchor),
        ])
    }

    func showRecording() {
        meter.doubleValue = 0
        show(symbol: "ear.fill", text: nil, showsMeter: true, seconds: nil)
    }

    func setLevel(_ level: Float) {
        meter.doubleValue = Double(level)
    }

    /// text 是已经显示的预览文字，传入时代替“识别中”。
    func showRecognizing(text: String? = nil) {
        show(symbol: "waveform", text: text ?? "识别中", showsMeter: false, seconds: nil)
    }

    /// 录音时在音量条右侧显示预览文字。不改变图标和音量条，浮窗留在原来的屏幕上。
    func showPreview(_ text: String) {
        label.stringValue = text
        label.isHidden = text.isEmpty
        place(on: panel.screen)
    }

    func showMessage(_ text: String, seconds: TimeInterval = 3) {
        show(symbol: "exclamationmark.triangle", text: text, showsMeter: false, seconds: seconds)
    }

    func hide() {
        hideWork?.cancel()
        panel.orderOut(nil)
    }

    private func show(symbol: String, text: String?, showsMeter: Bool, seconds: TimeInterval?) {
        hideWork?.cancel()
        icon.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
        meter.isHidden = !showsMeter
        label.stringValue = text ?? ""
        label.isHidden = text == nil

        // 放在鼠标所在屏幕的下方中间。
        let mouse = NSEvent.mouseLocation
        place(on: NSScreen.screens.first { NSMouseInRect(mouse, $0.frame, false) } ?? NSScreen.main)

        if let seconds {
            let work = DispatchWorkItem { [weak self] in self?.panel.orderOut(nil) }
            hideWork = work
            DispatchQueue.main.asyncAfter(deadline: .now() + seconds, execute: work)
        }
    }

    /// 按内容大小放到 screen 的下方中间并显示。
    private func place(on screen: NSScreen?) {
        let size = stack.fittingSize
        if let area = (screen ?? NSScreen.main)?.visibleFrame {
            panel.setFrame(NSRect(x: area.midX - size.width / 2, y: area.minY + 80, width: size.width, height: size.height), display: true)
        }
        panel.orderFrontRegardless()
    }
}
