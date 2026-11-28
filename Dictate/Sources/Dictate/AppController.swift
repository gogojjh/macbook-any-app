import AppKit
import AVFoundation
import DictateCore
import DictateEngine

@MainActor
final class AppController: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private enum Phase { case idle, recording, recognizing }

    private let settings = Settings()
    private let service = RecognitionService()
    private let recorder = AudioRecorder()
    private let indicator = IndicatorPanel()
    private let inputSource = InputSourceKeeper()
    private lazy var settingsWindow = SettingsWindowController(settings: settings) { [weak self] in
        self?.updateStatusIcon()
    }
    private var statusItem: NSStatusItem!
    private var keyMonitor: KeyMonitor?
    private var accessibilityTimer: Timer?
    private var gesture = FnGesture()
    private var holdTimer: Timer?
    private var phase = Phase.idle
    private var lastResult: String?

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.mainMenu = makeMainMenu()
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        let menu = NSMenu()
        menu.delegate = self
        menu.autoenablesItems = false
        statusItem.menu = menu
        recorder.onLevel = { [weak self] level in
            MainActor.assumeIsolated { self?.indicator.setLevel(level) }
        }
        startKeyMonitor()
        // 启动时就在后台加载模型，之后常驻内存，按 Fn 时直接识别。
        if service.modelExists { service.preload() }
        updateStatusIcon()
    }

    // MARK: 按键

    private func startKeyMonitor() {
        let options = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary
        if AXIsProcessTrustedWithOptions(options), startTap() { return }
        // 等用户在系统设置里打开辅助功能权限。
        accessibilityTimer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] timer in
            MainActor.assumeIsolated {
                guard let self, AXIsProcessTrusted(), self.startTap() else { return }
                timer.invalidate()
                self.accessibilityTimer = nil
                self.updateStatusIcon()
            }
        }
    }

    private func startTap() -> Bool {
        let monitor = KeyMonitor { [weak self] event in self?.handle(event) ?? false }
        guard monitor.start() else { return false }
        keyMonitor = monitor
        return true
    }

    /// 返回 true 表示拦下这个按键。
    private func handle(_ event: FnGesture.Event) -> Bool {
        let output = gesture.handle(event)
        switch output.action {
        case .none:
            break
        case .armTimer:
            inputSource.save()
            let timer = Timer(timeInterval: FnGesture.holdThreshold, repeats: false) { [weak self] _ in
                MainActor.assumeIsolated { _ = self?.handle(.holdElapsed) }
            }
            // .common 模式下打开菜单时也照常计时。
            RunLoop.main.add(timer, forMode: .common)
            holdTimer = timer
        case .cancelTimer:
            holdTimer?.invalidate()
            holdTimer = nil
            // 短按 Fn 或按着 Fn 又按了别的键，都不是要录音，输入法的变化留给系统处理。
            inputSource.discard()
        case .start:
            holdTimer = nil
            startRecording()
        case .stop:
            stopRecording()
        case .cancel:
            cancelRecording()
        }
        // 按住后松开 Fn 时系统可能切换输入法，切回按下时的输入法。短按时上面已经 discard，这里不起作用。
        if event == .fnUp { inputSource.restoreSoon() }
        return output.swallow
    }

    // MARK: 录音与识别

    private func startRecording() {
        guard phase == .idle else {
            // 上一句还在识别时不录音，提示一下，免得用户以为在录而白说。
            if phase == .recognizing {
                indicator.showMessage("上一句还在识别，请稍后再说", seconds: 2)
                // 提示消失后，如果还在识别，把“识别中”浮标放回来。
                DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
                    if self?.phase == .recognizing { self?.indicator.showRecognizing() }
                }
            }
            return
        }
        switch AVCaptureDevice.authorizationStatus(for: .audio) {
        case .authorized:
            break
        case .notDetermined:
            AVCaptureDevice.requestAccess(for: .audio) { _ in }
            indicator.showMessage("允许使用麦克风后，再按住 Fn 说话")
            return
        default:
            indicator.showMessage("麦克风未授权：系统设置 → 隐私与安全性 → 麦克风")
            return
        }
        guard service.modelExists else {
            indicator.showMessage("没有识别模型，请先运行 scripts/fetch-deps.sh")
            return
        }
        do {
            try recorder.start()
        } catch {
            indicator.showMessage("无法录音：\(error.localizedDescription)")
            return
        }
        phase = .recording
        indicator.showRecording()
        updateStatusIcon()
    }

    private func stopRecording() {
        guard phase == .recording else { return }
        let samples = recorder.stop()
        // 不到 0.3 秒或没有说话声时不识别。
        guard samples.count >= 4800, SpeechDetector.hasSpeech(samples) else {
            finish()
            return
        }
        phase = .recognizing
        indicator.showRecognizing()
        updateStatusIcon()
        let pipeline = settings.makePipeline()
        Task {
            do {
                let text = pipeline.process(try await service.recognize(samples))
                if !text.isEmpty {
                    Paster.paste(text)
                    lastResult = text
                }
                finish()
            } catch {
                finish(message: "识别失败：\(error.localizedDescription)")
            }
        }
    }

    private func cancelRecording() {
        guard phase == .recording else { return }
        _ = recorder.stop()
        finish()
    }

    private func finish(message: String? = nil) {
        phase = .idle
        if let message {
            indicator.showMessage(message)
        } else {
            indicator.hide()
        }
        updateStatusIcon()
    }

    // MARK: 菜单

    private func updateStatusIcon() {
        let symbol: String
        if keyMonitor == nil || !service.modelExists {
            symbol = "exclamationmark.triangle"
        } else {
            switch phase {
            case .idle: symbol = "mic"
            case .recording: symbol = "mic.fill"
            case .recognizing: symbol = "ellipsis"
            }
        }
        let image = NSImage(systemSymbolName: symbol, accessibilityDescription: "Dictate")
        image?.isTemplate = true
        statusItem.button?.image = image
    }

    /// 每次打开菜单时重建，显示最新状态。
    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        if keyMonitor == nil {
            menu.addItem(item("需要辅助功能权限（点此打开系统设置）", action: #selector(openAccessibilitySettings)))
            menu.addItem(.separator())
        }
        if !service.modelExists {
            let missing = NSMenuItem(title: "没有识别模型，请运行 scripts/fetch-deps.sh", action: nil, keyEquivalent: "")
            missing.isEnabled = false
            menu.addItem(missing)
            menu.addItem(.separator())
        }

        let again = item("再次粘贴上一次结果", action: #selector(pasteLastResult))
        again.isEnabled = lastResult != nil
        menu.addItem(again)

        menu.addItem(.separator())
        menu.addItem(item("设置…", action: #selector(openSettings), key: ","))
        let quit = NSMenuItem(title: "退出 Dictate", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        quit.target = NSApp
        menu.addItem(quit)
    }

    private func item(_ title: String, action: Selector, key: String = "") -> NSMenuItem {
        let item = NSMenuItem(title: title, action: action, keyEquivalent: key)
        item.target = self
        return item
    }

    @objc private func openAccessibilitySettings() {
        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")!)
    }

    @objc private func pasteLastResult() {
        guard let lastResult else { return }
        // 等菜单关闭、焦点回到原来的程序。
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) {
            Paster.paste(lastResult)
        }
    }

    @objc private func openSettings() {
        settingsWindow.show()
    }

    /// 没有主菜单时，设置窗口里的 ⌘C、⌘V、⌘A 等快捷键不起作用。菜单栏不显示它。
    private func makeMainMenu() -> NSMenu {
        let edit = NSMenu(title: "编辑")
        edit.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "重做", action: Selector(("redo:")), keyEquivalent: "z").keyEquivalentModifierMask = [.command, .shift]
        edit.addItem(.separator())
        edit.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "拷贝", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        edit.addItem(.separator())
        edit.addItem(withTitle: "关闭窗口", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        let editItem = NSMenuItem()
        editItem.submenu = edit
        let main = NSMenu()
        main.addItem(editItem)
        return main
    }
}
