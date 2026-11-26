import AppKit

/// 显示单张图片的滚动视图。放大倍率 1.0 表示实际大小（1 个图片像素对应 1 个屏幕像素）。
final class ImageCanvasView: NSScrollView {
    static let background = NSColor(white: 0.12, alpha: 1)
    private static let zoomStep: CGFloat = 1.25

    private let imageView = PanningImageView()
    private let placeholder = NSTextField(labelWithString: "")
    private let toast = NSTextField(labelWithString: "")
    private var toastTimer: Timer?

    /// 为 true 时窗口大小变化后自动重新适合窗口。适合窗口时放大用平滑插值，
    /// 手动放大时用最近邻，方便看清单个像素。
    private(set) var isFitting = true {
        didSet { imageView.layer?.magnificationFilter = isFitting ? .linear : .nearest }
    }
    /// 原图按方向和用户变换校正后的像素尺寸。
    private(set) var pixelSize: CGSize = .zero

    var hasImage: Bool { imageView.image != nil }

    override init(frame: NSRect) {
        super.init(frame: frame)
        contentView = CenteringClipView()
        documentView = imageView
        drawsBackground = true
        backgroundColor = Self.background
        hasVerticalScroller = true
        hasHorizontalScroller = true
        autohidesScrollers = true
        scrollerStyle = .overlay
        allowsMagnification = true
        minMagnification = 0.02
        maxMagnification = 16
        setupLabel(placeholder, size: 15, color: .secondaryLabelColor)
        setupLabel(toast, size: 13, color: .white)
        toast.wantsLayer = true
        toast.layer?.backgroundColor = NSColor(white: 0, alpha: 0.7).cgColor
        toast.layer?.cornerRadius = 6
        toast.alphaValue = 0
        NotificationCenter.default.addObserver(
            self, selector: #selector(userMagnified), name: NSScrollView.didEndLiveMagnifyNotification, object: self
        )
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    private func setupLabel(_ label: NSTextField, size: CGFloat, color: NSColor) {
        label.font = .systemFont(ofSize: size)
        label.textColor = color
        label.alignment = .center
        label.translatesAutoresizingMaskIntoConstraints = false
        addSubview(label)
        NSLayoutConstraint.activate([
            label.centerXAnchor.constraint(equalTo: centerXAnchor),
            label === toast
                ? label.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -24)
                : label.centerYAnchor.constraint(equalTo: centerYAnchor),
            label.widthAnchor.constraint(lessThanOrEqualTo: widthAnchor, constant: -40),
        ])
    }

    /// 回调：放大倍率变化后，控制器可能需要换成更高分辨率的图片。
    var onMagnificationChange: (() -> Void)?

    // MARK: 显示内容

    /// 显示新图片并重置为适合窗口。
    func show(_ image: CGImage, pixelSize: CGSize) {
        placeholder.stringValue = ""
        self.pixelSize = pixelSize
        imageView.image = image
        imageView.frame = NSRect(origin: .zero, size: pointSize(of: pixelSize))
        zoomToFit()
    }

    /// 换成同一张图片的更高分辨率版本，保持当前缩放和位置。
    func replaceImage(_ image: CGImage) {
        imageView.image = image
    }

    /// 图片无法解码时显示文件名。
    func showPlaceholder(_ text: String) {
        imageView.image = nil
        imageView.frame = .zero
        pixelSize = .zero
        placeholder.stringValue = text
    }

    /// 底部弹出一条短提示，2 秒后淡出。
    func showToast(_ text: String) {
        toast.stringValue = "  \(text)  "
        toast.alphaValue = 1
        toastTimer?.invalidate()
        toastTimer = Timer.scheduledTimer(withTimeInterval: 2, repeats: false) { [weak self] _ in
            NSAnimationContext.runAnimationGroup { _ in self?.toast.animator().alphaValue = 0 }
        }
    }

    // MARK: 缩放

    /// 屏幕上实际显示的图片长边（像素），用于判断是否需要更清晰的版本。
    var displayedLongSide: CGFloat { max(pixelSize.width, pixelSize.height) * magnification }

    /// 画布本身的长边（像素）。适合窗口时图片不会超过这个尺寸。
    var canvasLongSide: CGFloat {
        let scale = window?.backingScaleFactor ?? NSScreen.main?.backingScaleFactor ?? 2
        return max(contentSize.width, contentSize.height) * scale
    }

    func zoomToFit() {
        isFitting = true
        guard hasImage, pixelSize.width > 0, pixelSize.height > 0 else { return }
        let available = contentSize
        let points = pointSize(of: pixelSize)
        // 小图也放大到填满窗口（最多放大到 maxMagnification）。
        let scale = min(available.width / points.width, available.height / points.height)
        magnification = scale
        onMagnificationChange?()
    }

    func zoomToActualSize() {
        isFitting = false
        setMagnification(1, centeredAt: visibleCenter)
        onMagnificationChange?()
    }

    func toggleZoom() {
        if isFitting { zoomToActualSize() } else { zoomToFit() }
    }

    func zoomIn() { zoom(by: Self.zoomStep) }
    func zoomOut() { zoom(by: 1 / Self.zoomStep) }

    private func zoom(by factor: CGFloat) {
        guard hasImage else { return }
        isFitting = false
        setMagnification(magnification * factor, centeredAt: visibleCenter)
        onMagnificationChange?()
    }

    @objc private func userMagnified() {
        isFitting = false
        onMagnificationChange?()
    }

    private var visibleCenter: NSPoint {
        let visible = contentView.documentVisibleRect
        return NSPoint(x: visible.midX, y: visible.midY)
    }

    private func pointSize(of pixels: CGSize) -> CGSize {
        let scale = window?.backingScaleFactor ?? NSScreen.main?.backingScaleFactor ?? 2
        return CGSize(width: pixels.width / scale, height: pixels.height / scale)
    }

    override func layout() {
        super.layout()
        if isFitting { zoomToFit() }
    }
}

/// 图片小于窗口时让它居中，而不是贴在左下角。
final class CenteringClipView: NSClipView {
    override func constrainBoundsRect(_ proposedBounds: NSRect) -> NSRect {
        var rect = super.constrainBoundsRect(proposedBounds)
        guard let document = documentView else { return rect }
        let size = document.frame.size
        if rect.width > size.width { rect.origin.x = (size.width - rect.width) / 2 }
        if rect.height > size.height { rect.origin.y = (size.height - rect.height) / 2 }
        return rect
    }

    /// 图片四周的空白处按住拖动，移动窗口。
    override func mouseDown(with event: NSEvent) {
        window?.performDrag(with: event)
    }
}

/// 画布的文档视图：绘制图片，处理拖动、双击和单键快捷键。
/// 图片比窗口大时拖动平移图片，图片完整显示时拖动移动窗口。
final class PanningImageView: NSView {
    var image: CGImage? {
        didSet { layer?.contents = image }
    }

    private var dragStart: NSPoint?

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.contentsGravity = .resize
        layer?.magnificationFilter = .linear
        layer?.minificationFilter = .trilinear
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override var acceptsFirstResponder: Bool { true }
    override var wantsUpdateLayer: Bool { true }
    override func updateLayer() { layer?.contents = image }

    override func keyDown(with event: NSEvent) {
        if let action = KeyCommands.action(for: event), NSApp.sendAction(action, to: nil, from: self) { return }
        super.keyDown(with: event)
    }

    override func mouseDown(with event: NSEvent) {
        if event.clickCount == 2 {
            NSApp.sendAction(#selector(ViewerActions.toggleZoom(_:)), to: nil, from: self)
            return
        }
        guard canPan else {
            window?.performDrag(with: event)
            return
        }
        dragStart = event.locationInWindow
        NSCursor.closedHand.push()
    }

    /// 图片超出可见区域时才能平移。两者都在文档坐标里，放大倍率不影响比较。
    private var canPan: Bool {
        guard let clip = superview as? NSClipView else { return false }
        return frame.width > clip.bounds.width + 0.5 || frame.height > clip.bounds.height + 0.5
    }

    override func mouseDragged(with event: NSEvent) {
        guard let start = dragStart, let clip = superview as? NSClipView,
              let scrollView = enclosingScrollView
        else { return }
        let now = event.locationInWindow
        let scale = scrollView.magnification
        var origin = clip.bounds.origin
        origin.x -= (now.x - start.x) / scale
        origin.y -= (now.y - start.y) / scale
        clip.scroll(to: clip.constrainBoundsRect(NSRect(origin: origin, size: clip.bounds.size)).origin)
        scrollView.reflectScrolledClipView(clip)
        dragStart = now
    }

    override func mouseUp(with event: NSEvent) {
        if dragStart != nil { NSCursor.pop() }
        dragStart = nil
    }
}
