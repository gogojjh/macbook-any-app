import AVFoundation
import AppKit
import PeekCore

/// 一个查看窗口：持有当前文件夹、当前图片的变换，并实现所有菜单动作。
final class ViewerWindowController: NSWindowController, NSWindowDelegate, NSMenuItemValidation, ViewerActions {
    private static let thumbnailsKey = "showThumbnails"
    private static let infoKey = "showInfo"

    private let canvas = ImageCanvasView()
    private let video = VideoPlayerView()
    private let thumbnails = ThumbnailStripView()
    private let infoPanel = InfoPanelView()
    private let emptyLabel = NSTextField(labelWithString: "把图片或文件夹拖到这里，或按 ⌘O 打开")
    private let loader = ImageLoader()

    private var folder: ImageFolder?
    /// 监视当前文件夹，外部新增或删除文件时刷新列表。
    private var watcher: DirectoryWatcher?
    private var transform = ImageTransform.identity
    /// 当前图片解码后的版本（未应用用户变换）。
    private var loaded: ImageLoader.LoadedImage?
    /// 正在后台解码的更清晰版本的长边，避免重复请求。
    private var pendingSharpSize: Int?
    /// 每次 showCurrent（包括保存后重新显示）加一。之前发出的解码回调代数不符，直接丢弃。
    private var displayGeneration = 0

    var onClose: (() -> Void)?
    var isEmpty: Bool { folder == nil }
    /// 当前打开的文件夹。
    var directory: URL? { folder?.directory }

    init() {
        let window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1000, height: 700),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered, defer: false
        )
        window.appearance = NSAppearance(named: .darkAqua)
        window.backgroundColor = ImageCanvasView.background
        window.minSize = NSSize(width: 400, height: 300)
        window.collectionBehavior = [.fullScreenPrimary]
        window.title = "Peek"
        window.tabbingMode = .disallowed
        super.init(window: window)
        window.delegate = self
        buildLayout(in: window)
        if !window.setFrameUsingName("PeekViewer") { window.center() }
        window.setFrameAutosaveName("PeekViewer")
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    private func buildLayout(in window: NSWindow) {
        let root = DropView()
        root.onDrop = { [weak self] url in self?.open(url) }

        // 画布和视频播放器叠在同一个位置，按当前文件类型显示其中一个。
        let media = NSView()
        for view in [canvas, video] as [NSView] {
            view.translatesAutoresizingMaskIntoConstraints = false
            media.addSubview(view)
            NSLayoutConstraint.activate([
                view.topAnchor.constraint(equalTo: media.topAnchor),
                view.bottomAnchor.constraint(equalTo: media.bottomAnchor),
                view.leadingAnchor.constraint(equalTo: media.leadingAnchor),
                view.trailingAnchor.constraint(equalTo: media.trailingAnchor),
            ])
        }
        video.isHidden = true

        let top = NSStackView(views: [media, infoPanel])
        top.orientation = .horizontal
        top.spacing = 0
        top.distribution = .fill
        media.setContentHuggingPriority(.defaultLow, for: .horizontal)

        let column = NSStackView(views: [top, thumbnails])
        column.orientation = .vertical
        column.spacing = 0
        column.distribution = .fill
        column.translatesAutoresizingMaskIntoConstraints = false
        root.addSubview(column)

        emptyLabel.textColor = .secondaryLabelColor
        emptyLabel.font = .systemFont(ofSize: 15)
        emptyLabel.translatesAutoresizingMaskIntoConstraints = false
        root.addSubview(emptyLabel)

        NSLayoutConstraint.activate([
            column.topAnchor.constraint(equalTo: root.topAnchor),
            column.bottomAnchor.constraint(equalTo: root.bottomAnchor),
            column.leadingAnchor.constraint(equalTo: root.leadingAnchor),
            column.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            top.widthAnchor.constraint(equalTo: column.widthAnchor),
            thumbnails.widthAnchor.constraint(equalTo: column.widthAnchor),
            emptyLabel.centerXAnchor.constraint(equalTo: root.centerXAnchor),
            emptyLabel.centerYAnchor.constraint(equalTo: root.centerYAnchor),
        ])

        UserDefaults.standard.register(defaults: [Self.thumbnailsKey: true])
        thumbnails.isHidden = !UserDefaults.standard.bool(forKey: Self.thumbnailsKey)
        infoPanel.isHidden = !UserDefaults.standard.bool(forKey: Self.infoKey)
        thumbnails.onSelect = { [weak self] index in self?.select(index) }
        canvas.onMagnificationChange = { [weak self] in self?.upgradeResolutionIfNeeded() }

        window.contentView = root
        window.initialFirstResponder = canvas.documentView
        window.makeFirstResponder(canvas.documentView)
    }

    // MARK: 打开与切换

    func open(_ url: URL) {
        do {
            folder = try ImageFolder(opening: url)
            watch(folder?.directory)
            emptyLabel.isHidden = true
            transform = .identity
            thumbnails.reload(files: folder?.files ?? [], selected: folder?.currentIndex)
            showCurrent()
            NSDocumentController.shared.noteNewRecentDocumentURL(url)
        } catch {
            canvas.showToast(FileActions.message(for: error))
        }
    }

    /// 在已打开的文件夹里切到这张图片。传入文件夹本身时保持当前图片；
    /// 图片不在列表里（例如打开后才新增的文件）时重新打开。
    func show(_ url: URL) {
        guard let folder else { return open(url) }
        let target = url.normalizedFileURL
        if target == folder.directory.normalizedFileURL { return }
        guard let index = folder.files.firstIndex(where: { $0.normalizedFileURL == target }) else { return open(url) }
        if index != folder.currentIndex { select(index) }
    }

    private func select(_ index: Int) {
        guard folder?.select(index) == true else { return }
        transform = .identity
        showCurrent()
    }

    /// 显示 folder.current。文件若已被外部删除，刷新列表并跳到最近的一张。
    private func showCurrent() {
        displayGeneration += 1
        let generation = displayGeneration
        guard let folder, let url = folder.current else { return showEmptyState() }
        guard FileManager.default.fileExists(atPath: url.path) else { return reloadFolder() }

        updateChrome()
        loaded = nil
        pendingSharpSize = nil
        thumbnails.select(folder.currentIndex)
        // 视频不经过图片解码器，预加载也只针对图片。
        let neighborImages = folder.neighbors.filter { !SupportedTypes.isVideo($0) }
        loader.keep(only: SupportedTypes.isVideo(url) ? neighborImages : [url] + neighborImages)
        loader.preload(neighborImages)
        if SupportedTypes.isVideo(url) { return showVideo(url, generation: generation) }

        video.stop()
        video.isHidden = true
        canvas.isHidden = false
        loader.maxPixelSize = Self.roundedDecodeSize(canvas.canvasLongSide)
        loader.load(url) { [weak self] result in
            guard let self, self.displayGeneration == generation, self.folder?.current == url else { return }
            self.loaded = result
            self.render(resetZoom: true)
            if result?.isAnimated == true { self.animate(url, generation: generation) }
        }
        let rows = ImageMetadata.read(from: url)?.displayRows(fileName: url.lastPathComponent)
        infoPanel.show(rows ?? [InfoRow(label: "文件名", value: url.lastPathComponent)])
    }

    /// 逐帧播放动图（GIF、APNG、WebP）。每帧都套用当前的旋转和翻转。
    /// 切换到别的文件、重新显示（代数变化）或窗口关闭后停止。
    private func animate(_ url: URL, generation: Int) {
        // 回调在主线程，按文件里的帧间隔和循环次数播放。
        CGAnimateImageAtURLWithBlock(url as CFURL, nil) { [weak self] _, frame, stop in
            guard let self, self.displayGeneration == generation, self.folder?.current == url else {
                stop.pointee = true
                return
            }
            let image = self.transform.isIdentity ? frame : self.transform.apply(to: frame)
            if let image { self.canvas.replaceImage(image) }
        }
    }

    private var isShowingVideo: Bool { !video.isHidden }

    /// 显示并自动播放视频。时长和画面尺寸在后台读出后补进信息面板。
    private func showVideo(_ url: URL, generation: Int) {
        canvas.showPlaceholder("")
        canvas.isHidden = true
        video.isHidden = false
        video.play(url)

        let fileSize = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize).map(Int64.init)
        var info = VideoInfo(fileSize: fileSize)
        infoPanel.show(info.displayRows(fileName: url.lastPathComponent))
        Task { @MainActor [weak self] in
            let asset = AVURLAsset(url: url)
            info.duration = try? await asset.load(.duration).seconds
            if let track = try? await asset.loadTracks(withMediaType: .video).first,
               let (size, rotation) = try? await track.load(.naturalSize, .preferredTransform) {
                // 竖拍的视频靠 preferredTransform 旋转，按旋转后的尺寸显示。
                let shown = size.applying(rotation)
                info.pixelSize = PixelSize(width: Int(abs(shown.width)), height: Int(abs(shown.height)))
            }
            guard let self, self.displayGeneration == generation, self.folder?.current == url else { return }
            self.infoPanel.show(info.displayRows(fileName: url.lastPathComponent))
        }
    }

    /// 把解码好的图片按当前变换显示出来。
    private func render(resetZoom: Bool) {
        guard let url = folder?.current else { return }
        guard let loaded, let image = transform.isIdentity ? loaded.image : transform.apply(to: loaded.image) else {
            canvas.showPlaceholder("无法显示 \(url.lastPathComponent)")
            return
        }
        var size = loaded.pixelSize
        if transform.swapsDimensions { size = CGSize(width: size.height, height: size.width) }
        if resetZoom {
            canvas.show(image, pixelSize: size)
        } else {
            canvas.replaceImage(image)
        }
    }

    /// 显示尺寸超过已解码的分辨率时（放大或把窗口拉大），在后台解码更清晰的版本并替换。
    private func upgradeResolutionIfNeeded() {
        // 动图逐帧播放的是原尺寸帧，不需要更清晰的版本。
        guard let url = folder?.current, let current = loaded, !current.isAnimated else { return }
        let needed = Int(canvas.displayedLongSide.rounded(.up))
        guard CGFloat(needed) > CGFloat(current.decodedLongSide) * 1.05,
              current.decodedLongSide < current.originalLongSide
        else { return }
        let target = min(Self.roundedDecodeSize(CGFloat(needed)), current.originalLongSide)
        guard target > (pendingSharpSize ?? 0) else { return }
        pendingSharpSize = target
        let generation = displayGeneration
        loader.loadSharper(url, maxPixelSize: target) { [weak self] result in
            // 代数变了说明 showCurrent 已经重置过 pendingSharpSize，这里不能再动它。
            guard let self, self.displayGeneration == generation else { return }
            // 无论结果如何都结束自己这次请求；更大的请求还在进行时保留它。
            if self.pendingSharpSize == target { self.pendingSharpSize = nil }
            // 多个请求可能乱序完成，比当前显示的还小的结果直接丢掉。
            guard let result, self.folder?.current == url,
                  result.decodedLongSide > (self.loaded?.decodedLongSide ?? 0)
            else { return }
            self.loaded = result
            self.render(resetZoom: false)
        }
    }

    /// 解码尺寸向上取整到 512 的倍数，至少 1024，减少窗口微调时的重复解码。
    private static func roundedDecodeSize(_ pixels: CGFloat) -> Int {
        max(1024, Int((pixels / 512).rounded(.up)) * 512)
    }

    private func reloadFolder() {
        folder?.refresh()
        thumbnails.reload(files: folder?.files ?? [], selected: folder?.currentIndex)
        if folder?.isEmpty ?? true { showEmptyState() } else { showCurrent() }
    }

    private func watch(_ directory: URL?) {
        guard watcher?.directory != directory else { return }
        watcher = directory.flatMap { DirectoryWatcher($0) { [weak self] in self?.folderDidChange() } }
    }

    /// 文件夹内容变了：列表有变化才刷新。当前文件还在时不重新显示，正在播放的视频不受影响。
    private func folderDidChange() {
        guard var updated = folder else { return }
        let current = updated.current
        updated.refresh()
        guard updated.files != folder?.files else { return }
        folder = updated
        thumbnails.reload(files: updated.files, selected: updated.currentIndex)
        if updated.isEmpty {
            showEmptyState()
        } else if updated.current != current {
            transform = .identity
            showCurrent()
        } else {
            updateChrome()
        }
    }

    private func showEmptyState() {
        folder = nil
        watch(nil)
        loaded = nil
        video.stop()
        video.isHidden = true
        canvas.isHidden = false
        transform = .identity
        canvas.showPlaceholder("")
        thumbnails.reload(files: [], selected: nil)
        infoPanel.show([])
        emptyLabel.isHidden = false
        window?.title = "Peek"
        window?.representedURL = nil
        window?.isDocumentEdited = false
    }

    private func updateChrome() {
        window?.title = folder?.titleText ?? "Peek"
        window?.representedURL = folder?.current
        window?.isDocumentEdited = !transform.isIdentity
    }

    private func changeTransform(_ change: (ImageTransform) -> ImageTransform) {
        guard loaded != nil else { return }
        transform = change(transform)
        updateChrome()
        render(resetZoom: true)
    }

    // MARK: ViewerActions

    @objc func showPrevious(_ sender: Any?) {
        guard folder?.previous() == true else { return }
        transform = .identity
        showCurrent()
    }

    @objc func showNext(_ sender: Any?) {
        guard folder?.next() == true else { return }
        transform = .identity
        showCurrent()
    }

    // 视频里 ↑ / ↓ 调节音量。
    @objc func zoomIn(_ sender: Any?) { isShowingVideo ? changeVolume(by: 0.1) : canvas.zoomIn() }
    @objc func zoomOut(_ sender: Any?) { isShowingVideo ? changeVolume(by: -0.1) : canvas.zoomOut() }

    private func changeVolume(by delta: Float) {
        let volume = video.changeVolume(by: delta)
        video.showToast("音量 \(Int((volume * 100).rounded()))%")
    }

    @objc func togglePlayPause(_ sender: Any?) { video.togglePlayPause() }

    /// ⇧→ / ⇧← 每次跳过的秒数。
    static let seekStep: Double = 5

    @objc func seekForward(_ sender: Any?) { seek(by: Self.seekStep) }
    @objc func seekBackward(_ sender: Any?) { seek(by: -Self.seekStep) }

    private func seek(by seconds: Double) {
        guard let time = video.seek(by: seconds) else { return }
        let direction = seconds > 0 ? "快进" : "快退"
        video.showToast("\(direction) \(Int(abs(seconds))) 秒  \(VideoInfo.formatDuration(time))")
    }
    @objc func zoomToFit(_ sender: Any?) { canvas.zoomToFit() }
    @objc func zoomToActualSize(_ sender: Any?) { canvas.zoomToActualSize() }
    @objc func toggleZoom(_ sender: Any?) { canvas.toggleZoom() }
    @objc func rotateClockwise(_ sender: Any?) { changeTransform { $0.rotatedClockwise() } }
    @objc func rotateCounterclockwise(_ sender: Any?) { changeTransform { $0.rotatedCounterclockwise() } }
    @objc func flipHorizontal(_ sender: Any?) { changeTransform { $0.flippedHorizontally() } }
    @objc func flipVertical(_ sender: Any?) { changeTransform { $0.flippedVertically() } }

    @objc func toggleThumbnails(_ sender: Any?) {
        thumbnails.isHidden.toggle()
        UserDefaults.standard.set(!thumbnails.isHidden, forKey: Self.thumbnailsKey)
    }

    @objc func toggleInfo(_ sender: Any?) {
        infoPanel.isHidden.toggle()
        UserDefaults.standard.set(!infoPanel.isHidden, forKey: Self.infoKey)
    }

    @objc func toggleFullScreenMode(_ sender: Any?) {
        window?.toggleFullScreen(nil)
    }

    @objc func moveToTrash(_ sender: Any?) {
        guard let index = folder?.currentIndex, let url = folder?.current else { return }
        do {
            try FileActions.moveToTrash(url)
        } catch {
            return canvas.showToast(FileActions.message(for: error))
        }
        loader.forget(url)
        folder?.remove(at: index)
        transform = .identity
        thumbnails.reload(files: folder?.files ?? [], selected: folder?.currentIndex)
        if folder?.isEmpty ?? true { showEmptyState() } else { showCurrent() }
    }

    @objc func revealInFinder(_ sender: Any?) {
        guard let url = folder?.current else { return }
        FileActions.revealInFinder(url)
    }

    @objc func copy(_ sender: Any?) {
        guard let url = folder?.current else { return }
        FileActions.copyToPasteboard(url, displayed: loaded?.image)
        canvas.showToast("已拷贝")
    }

    @objc func renameImage(_ sender: Any?) {
        guard let window, let url = folder?.current else { return }
        FileActions.askForNewName(current: url, in: window) { [weak self] name in
            guard let self else { return }
            do {
                // 对话框打开期间文件夹可能被重新扫描，按 URL 重新找位置，避免改错文件。
                guard let index = self.folder?.files.firstIndex(of: url),
                      let newURL = try self.folder?.rename(at: index, to: name) else { return }
                self.loader.forget(url)
                self.thumbnails.reload(files: self.folder?.files ?? [], selected: self.folder?.currentIndex)
                self.updateChrome()
                let rows = ImageMetadata.read(from: newURL)?.displayRows(fileName: newURL.lastPathComponent)
                self.infoPanel.show(rows ?? [])
            } catch {
                self.canvas.showToast(FileActions.message(for: error))
            }
        }
    }

    @objc func saveTransform(_ sender: Any?) {
        guard let url = folder?.current, !transform.isIdentity else { return }
        do {
            try ImageSaver.save(transform, to: url)
        } catch {
            return canvas.showToast(FileActions.message(for: error))
        }
        transform = .identity
        loader.forget(url)
        thumbnails.invalidate(url)
        showCurrent()
        canvas.showToast("已保存")
    }

    // MARK: 菜单状态

    func validateMenuItem(_ menuItem: NSMenuItem) -> Bool {
        // 单键快捷键只在查看窗口是键窗口时生效，避免抢走重命名框或打开面板里的输入。
        guard window?.isKeyWindow == true else { return false }
        switch menuItem.action {
        case #selector(toggleThumbnails(_:)):
            menuItem.state = thumbnails.isHidden ? .off : .on
            return true
        case #selector(toggleInfo(_:)):
            menuItem.state = infoPanel.isHidden ? .off : .on
            return true
        case #selector(toggleFullScreenMode(_:)):
            return true
        case #selector(showPrevious(_:)):
            return (folder?.currentIndex ?? 0) > 0
        case #selector(showNext(_:)):
            guard let folder else { return false }
            return folder.currentIndex < folder.count - 1
        case #selector(saveTransform(_:)):
            return folder?.current != nil && !transform.isIdentity
        case #selector(togglePlayPause(_:)), #selector(seekForward(_:)), #selector(seekBackward(_:)):
            return isShowingVideo
        case #selector(zoomIn(_:)), #selector(zoomOut(_:)):
            // 视频里 ↑ / ↓ 调节音量，菜单标题跟着变。
            let zoomingIn = menuItem.action == #selector(zoomIn(_:))
            menuItem.title = isShowingVideo ? (zoomingIn ? "音量加大" : "音量减小") : (zoomingIn ? "放大" : "缩小")
            return isShowingVideo || loaded != nil
        case #selector(zoomToFit(_:)),
             #selector(zoomToActualSize(_:)), #selector(rotateClockwise(_:)),
             #selector(rotateCounterclockwise(_:)), #selector(flipHorizontal(_:)), #selector(flipVertical(_:)):
            return loaded != nil
        default:
            return folder?.current != nil
        }
    }

    // MARK: NSWindowDelegate

    func windowWillClose(_ notification: Notification) {
        video.stop()
        onClose?()
    }

    func windowDidChangeBackingProperties(_ notification: Notification) {
        if loaded != nil { render(resetZoom: true) }
    }
}

extension URL {
    /// 规范化并解析符号链接后的文件 URL，用来判断两个 URL 是否指向同一个文件或文件夹。
    var normalizedFileURL: URL { standardizedFileURL.resolvingSymlinksInPath() }
}

/// 窗口的根视图，接受从访达拖进来的图片或文件夹。
final class DropView: NSView {
    var onDrop: ((URL) -> Void)?

    override init(frame: NSRect) {
        super.init(frame: frame)
        registerForDraggedTypes([.fileURL])
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    private func droppedURL(_ info: NSDraggingInfo) -> URL? {
        let options: [NSPasteboard.ReadingOptionKey: Any] = [.urlReadingFileURLsOnly: true]
        let urls = info.draggingPasteboard.readObjects(forClasses: [NSURL.self], options: options) as? [URL] ?? []
        return urls.first { url in
            var isDirectory: ObjCBool = false
            FileManager.default.fileExists(atPath: url.path, isDirectory: &isDirectory)
            return isDirectory.boolValue || SupportedTypes.isSupported(url)
        }
    }

    override func draggingEntered(_ sender: NSDraggingInfo) -> NSDragOperation {
        droppedURL(sender) == nil ? [] : .copy
    }

    override func performDragOperation(_ sender: NSDraggingInfo) -> Bool {
        guard let url = droppedURL(sender) else { return false }
        onDrop?(url)
        return true
    }
}
