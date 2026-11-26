import AVKit
import AppKit

/// 播放视频的视图：切换过来就自动播放，带系统的浮动控制条。音量在视频之间保持不变。
final class VideoPlayerView: AVPlayerView {
    private static let volumeKey = "videoVolume"
    private let toast = NSTextField(labelWithString: "")
    private var toastTimer: Timer?

    override init(frame: NSRect) {
        super.init(frame: frame)
        controlsStyle = .floating
        showsFullScreenToggleButton = false
        videoGravity = .resizeAspect
        wantsLayer = true
        layer?.backgroundColor = ImageCanvasView.background.cgColor
        UserDefaults.standard.register(defaults: [Self.volumeKey: 1.0])

        // 画面本身会吞掉鼠标按下，所以在画面和控制条之间垫一层，按住画面拖动移动窗口。
        if let overlay = contentOverlayView {
            let drag = WindowDragView(frame: overlay.bounds)
            drag.autoresizingMask = [.width, .height]
            overlay.addSubview(drag)
        }

        // 提示放在顶部，避开底部的控制条。
        toast.font = .systemFont(ofSize: 13)
        toast.textColor = .white
        toast.alignment = .center
        toast.wantsLayer = true
        toast.layer?.backgroundColor = NSColor(white: 0, alpha: 0.7).cgColor
        toast.layer?.cornerRadius = 6
        toast.alphaValue = 0
        toast.translatesAutoresizingMaskIntoConstraints = false
        addSubview(toast)
        NSLayoutConstraint.activate([
            toast.centerXAnchor.constraint(equalTo: centerXAnchor),
            toast.topAnchor.constraint(equalTo: topAnchor, constant: 24),
        ])
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    /// 不抢键盘焦点，方向键和空格始终交给菜单快捷键处理。
    override var acceptsFirstResponder: Bool { false }

    func play(_ url: URL) {
        let player = AVPlayer(url: url)
        player.volume = UserDefaults.standard.float(forKey: Self.volumeKey)
        self.player = player
        player.play()
    }

    /// 停止播放并释放文件。
    func stop() {
        player?.pause()
        player = nil
    }

    func togglePlayPause() {
        guard let player else { return }
        if player.timeControlStatus == .paused {
            // 已经播完时从头开始。
            if let item = player.currentItem, item.currentTime() >= item.duration { player.seek(to: .zero) }
            player.play()
        } else {
            player.pause()
        }
    }

    /// 前进（正数）或后退（负数）若干秒，不超出视频范围。返回跳到的时间（秒）。
    func seek(by seconds: Double) -> Double? {
        guard let player, let item = player.currentItem else { return nil }
        var target = max(0, player.currentTime().seconds + seconds)
        if item.duration.seconds.isFinite { target = min(target, item.duration.seconds) }
        player.seek(
            to: CMTime(seconds: target, preferredTimescale: 600), toleranceBefore: .zero, toleranceAfter: .zero
        )
        return target
    }

    /// 音量加减 delta（0 到 1 之间），返回调整后的音量。
    func changeVolume(by delta: Float) -> Float {
        let volume = min(1, max(0, (player?.volume ?? 1) + delta))
        player?.volume = volume
        UserDefaults.standard.set(volume, forKey: Self.volumeKey)
        return volume
    }

    /// 顶部弹出一条短提示，2 秒后淡出。
    func showToast(_ text: String) {
        toast.stringValue = "  \(text)  "
        toast.alphaValue = 1
        toastTimer?.invalidate()
        toastTimer = Timer.scheduledTimer(withTimeInterval: 2, repeats: false) { [weak self] _ in
            NSAnimationContext.runAnimationGroup { _ in self?.toast.animator().alphaValue = 0 }
        }
    }
}

/// 按住拖动移动窗口的透明视图。
final class WindowDragView: NSView {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    override func mouseDown(with event: NSEvent) {
        window?.performDrag(with: event)
    }
}
