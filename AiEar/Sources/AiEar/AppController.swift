import AppKit
import AVFoundation
import AiEarCore
import AiEarEngine

@MainActor
final class AppController: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private enum Phase { case idle, recording, recognizing }

    private let settings = Settings()
    private let service = RecognitionService()
    private let recorder = AudioRecorder()
    private let indicator = IndicatorPanel()
    private let inputSource = InputSourceKeeper()
    /// 录音边录边存盘，程序中途退出后下次启动时找回。识别结果也存盘。
    private let store = RecordingStore.standard()
    private var cleanupTimer: Timer?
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
    // 浮窗实时预览，只在录音期间使用。
    private var previewTimer: Timer?
    private var segmenter = PauseSegmenter()
    private var scheduler = PreviewScheduler()
    private var preview = LivePreview()
    private var previewPipeline = TextPipeline()
    /// 已经喂给 segmenter 的采样数，也就是目前录到的采样数。
    private var fedCount = 0
    private var previewBusy = false
    /// 每次开始和结束录音都加一，识别结果回来时编号变了就丢掉。
    private var recordingID = 0
    /// 松开 Fn 时浮窗里的预览文字，识别期间重新显示“识别中”浮标时沿用。
    private var recognizingText: String?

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
        lastResult = store.loadResult()
        updateStatusIcon()
        recoverLeftoverRecording()
        startCleanupTimer()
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
                    guard let self, self.phase == .recognizing else { return }
                    self.indicator.showRecognizing(text: self.recognizingText)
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
        // 存盘失败不影响录音，只是中途退出时找不回。
        try? store.begin()
        phase = .recording
        indicator.showRecording()
        updateStatusIcon()
        startPreview()
    }

    private func stopRecording() {
        guard phase == .recording else { return }
        recognizingText = preview.fullText.isEmpty ? nil : preview.display()
        // 识别出错时退而粘贴预览文字。
        let previewText = preview.fullText
        stopPreview()
        let samples = recorder.stop()
        if samples.count > fedCount { store.append(Array(samples[fedCount...])) }
        // 不到 0.3 秒或没有说话声时不识别。
        guard samples.count >= 4800, SpeechDetector.hasSpeech(samples) else {
            store.discardRecording()
            finish()
            return
        }
        phase = .recognizing
        indicator.showRecognizing(text: recognizingText)
        updateStatusIcon()
        let pipeline = settings.makePipeline()
        Task {
            do {
                let text = pipeline.process(try await service.recognize(samples))
                if !text.isEmpty {
                    Paster.paste(text)
                    remember(text)
                }
                store.discardRecording()
                finish()
            } catch {
                store.discardRecording()
                guard !previewText.isEmpty else {
                    finish(message: "识别失败：\(error.localizedDescription)")
                    return
                }
                Paster.paste(previewText)
                remember(previewText)
                finish(message: "识别出错，已粘贴预览文字")
            }
        }
    }

    private func remember(_ text: String) {
        lastResult = text
        store.saveResult(text)
    }

    /// 上次录音或识别时程序中途退出，留下了录音文件：在后台识别，结果存为“上一次结果”。
    /// 不自动粘贴，因为不知道现在光标在哪里。识别期间按 Fn 会提示稍后再说，不会覆盖录音文件。
    private func recoverLeftoverRecording() {
        guard service.modelExists, let samples = store.leftoverRecording() else { return }
        guard samples.count >= 4800, SpeechDetector.hasSpeech(samples) else {
            store.discardRecording()
            return
        }
        phase = .recognizing
        recognizingText = nil
        indicator.showRecognizing()
        updateStatusIcon()
        let pipeline = settings.makePipeline()
        Task {
            do {
                let text = pipeline.process(try await service.recognize(samples))
                store.discardRecording()
                guard !text.isEmpty else {
                    finish()
                    return
                }
                remember(text)
                finish(message: "已找回上次中途退出时说的话，可从菜单“再次粘贴上一次结果”粘贴", seconds: 6)
            } catch {
                store.discardRecording()
                finish(message: "找回上次的录音失败：\(error.localizedDescription)")
            }
        }
    }

    /// 存盘的录音和结果只保留 24 小时，启动时和之后每小时清理一次。
    private func startCleanupTimer() {
        store.cleanup(keepRecording: phase != .idle)
        let timer = Timer(timeInterval: 60 * 60, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated {
                guard let self else { return }
                self.store.cleanup(keepRecording: self.phase != .idle)
                if self.store.loadResult() == nil { self.lastResult = nil }
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        cleanupTimer = timer
    }

    private func cancelRecording() {
        guard phase == .recording else { return }
        stopPreview()
        _ = recorder.stop()
        store.discardRecording()
        finish()
    }

    private func finish(message: String? = nil, seconds: TimeInterval = 3) {
        phase = .idle
        if let message {
            indicator.showMessage(message, seconds: seconds)
        } else {
            indicator.hide()
        }
        updateStatusIcon()
    }

    // MARK: 浮窗预览

    private func startPreview() {
        recordingID += 1
        segmenter = PauseSegmenter()
        scheduler = PreviewScheduler()
        preview = LivePreview()
        previewPipeline = settings.makePipeline()
        fedCount = 0
        previewBusy = false
        // 每 0.1 秒取一次新录音，刷新才能做到 0.3 秒一次。
        let timer = Timer(timeInterval: 0.1, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.pollPreview() }
        }
        // .common 模式下打开菜单时也照常运行。
        RunLoop.main.add(timer, forMode: .common)
        previewTimer = timer
    }

    /// 停掉定时器并作废还没回来的预览结果。
    private func stopPreview() {
        previewTimer?.invalidate()
        previewTimer = nil
        recordingID += 1
    }

    private func pollPreview() {
        guard phase == .recording else { return }
        let fresh = recorder.samples(from: fedCount)
        fedCount += fresh.count
        store.append(fresh)
        for cut in segmenter.append(fresh) { scheduler.addCut(cut) }
        runNextPreview()
    }

    /// 同一时间最多识别一段。停顿处定稿，其余时间约每 0.3 秒刷新正在说的这一句。
    private func runNextPreview() {
        guard !previewBusy, let job = scheduler.nextJob(recorded: fedCount) else { return }
        let range: Range<Int>
        let commit: Bool
        switch job {
        case .commit(let r): range = r; commit = true
        case .tentative(let r): range = r; commit = false
        }
        let segment = recorder.samples(in: range)
        guard SpeechDetector.hasSpeech(segment) else {
            // 这一段只有安静，定稿时只清掉未定稿文字。
            if commit {
                preview.append("")
                indicator.showPreview(preview.display())
            }
            return
        }
        previewBusy = true
        let id = recordingID
        let pipeline = previewPipeline
        Task {
            let raw = (try? await service.recognize(segment)) ?? ""
            let text = pipeline.process(raw)
            guard id == recordingID else { return }
            previewBusy = false
            if commit {
                preview.append(text)
            } else {
                preview.setTentative(text)
            }
            indicator.showPreview(preview.display())
            runNextPreview()
        }
    }

    // MARK: 菜单

    private func updateStatusIcon() {
        let symbol: String
        if keyMonitor == nil || !service.modelExists {
            symbol = "exclamationmark.triangle"
        } else {
            switch phase {
            case .idle: symbol = "ear"
            case .recording: symbol = "ear.fill"
            case .recognizing: symbol = "ellipsis"
            }
        }
        let image = NSImage(systemSymbolName: symbol, accessibilityDescription: "AiEar")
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
        menu.addItem(item("关于 AiEar", action: #selector(showAbout)))
        let quit = NSMenuItem(title: "退出 AiEar", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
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

    @objc private func showAbout() {
        AboutPanel.show()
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
