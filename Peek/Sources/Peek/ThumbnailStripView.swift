import AVFoundation
import AppKit
import ImageIO
import PeekCore

/// 底部的横向缩略图条。只为可见的格子生成缩略图，几千张图也不卡。
final class ThumbnailStripView: NSScrollView, NSCollectionViewDataSource, NSCollectionViewDelegate {
    static let height: CGFloat = 92
    private static let itemSize = NSSize(width: 96, height: 76)

    private let collectionView = NonFocusingCollectionView()
    private let cache = NSCache<NSURL, CGImage>()
    private let queue = DispatchQueue(label: "peek.thumbnails", qos: .utility, attributes: .concurrent)
    private var files: [URL] = []
    private var selectedIndex: Int?

    var onSelect: ((Int) -> Void)?

    override init(frame: NSRect) {
        super.init(frame: frame)
        let layout = NSCollectionViewFlowLayout()
        layout.scrollDirection = .horizontal
        layout.itemSize = Self.itemSize
        layout.minimumLineSpacing = 6
        layout.sectionInset = NSEdgeInsets(top: 8, left: 8, bottom: 8, right: 8)
        collectionView.collectionViewLayout = layout
        collectionView.backgroundColors = [NSColor(white: 0.09, alpha: 1)]
        collectionView.isSelectable = true
        collectionView.dataSource = self
        collectionView.delegate = self
        collectionView.register(ThumbnailItem.self, forItemWithIdentifier: ThumbnailItem.identifier)
        collectionView.onClickItem = { [weak self] index in self?.userSelected(index) }
        documentView = collectionView
        hasHorizontalScroller = true
        scrollerStyle = .overlay
        autohidesScrollers = true
        cache.countLimit = 300
        translatesAutoresizingMaskIntoConstraints = false
        heightAnchor.constraint(equalToConstant: Self.height).isActive = true
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    func reload(files: [URL], selected: Int?) {
        self.files = files
        collectionView.reloadData()
        select(selected)
    }

    /// 文件内容变了（例如保存了旋转），丢掉旧缩略图。
    func invalidate(_ url: URL) {
        cache.removeObject(forKey: url as NSURL)
        if let index = files.firstIndex(of: url) {
            collectionView.reloadItems(at: [IndexPath(item: index, section: 0)])
        }
    }

    func select(_ index: Int?) {
        selectedIndex = index
        guard let index, files.indices.contains(index) else {
            collectionView.deselectAll(nil)
            return
        }
        let path = IndexPath(item: index, section: 0)
        collectionView.selectionIndexPaths = [path]
        if !isHidden { collectionView.scrollToItems(at: [path], scrollPosition: .centeredHorizontally) }
    }

    override var isHidden: Bool {
        didSet { if !isHidden { select(selectedIndex) } }
    }

    // MARK: 数据源

    func collectionView(_ collectionView: NSCollectionView, numberOfItemsInSection section: Int) -> Int {
        files.count
    }

    func collectionView(
        _ collectionView: NSCollectionView, itemForRepresentedObjectAt indexPath: IndexPath
    ) -> NSCollectionViewItem {
        let item = collectionView.makeItem(withIdentifier: ThumbnailItem.identifier, for: indexPath)
        guard let thumb = item as? ThumbnailItem else { return item }
        let url = files[indexPath.item]
        thumb.url = url
        thumb.toolTip = url.lastPathComponent
        thumb.isVideo = SupportedTypes.isVideo(url)
        if let cached = cache.object(forKey: url as NSURL) {
            thumb.thumbnail = cached
        } else {
            thumb.thumbnail = nil
            let size = Int(Self.itemSize.width * (window?.backingScaleFactor ?? 2))
            queue.async { [weak self] in
                Self.makeThumbnail(url, maxPixelSize: size) { image in
                    DispatchQueue.main.async {
                        guard let self, let image else { return }
                        self.cache.setObject(image, forKey: url as NSURL)
                        if thumb.url == url { thumb.thumbnail = image }
                    }
                }
            }
        }
        return thumb
    }

    func collectionView(_ collectionView: NSCollectionView, didSelectItemsAt indexPaths: Set<IndexPath>) {
        guard let index = indexPaths.first?.item else { return }
        userSelected(index)
    }

    private func userSelected(_ index: Int) {
        guard index != selectedIndex else { return }
        onSelect?(index)
    }

    /// 图片在当前线程同步生成。视频取第 1 秒附近的一帧（太短的视频取第一帧），异步返回。
    private static func makeThumbnail(_ url: URL, maxPixelSize: Int, completion: @escaping (CGImage?) -> Void) {
        if SupportedTypes.isVideo(url) {
            let generator = AVAssetImageGenerator(asset: AVURLAsset(url: url))
            generator.appliesPreferredTrackTransform = true
            generator.maximumSize = CGSize(width: maxPixelSize, height: maxPixelSize)
            generator.generateCGImageAsynchronously(for: CMTime(seconds: 1, preferredTimescale: 600)) { image, _, _ in
                if let image { return completion(image) }
                generator.generateCGImageAsynchronously(for: .zero) { image, _, _ in completion(image) }
            }
            return
        }
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else { return completion(nil) }
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: maxPixelSize,
        ]
        completion(CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary))
    }
}

/// 缩略图条不抢键盘焦点，单键快捷键和方向键始终留给画布。
/// NSCollectionView 在成为第一响应者失败时不会处理点击选中，所以这里自己把点中的格子报告出去，
/// 选中状态由控制器切换图片后通过 select(_:) 设置。
final class NonFocusingCollectionView: NSCollectionView {
    var onClickItem: ((Int) -> Void)?

    override var acceptsFirstResponder: Bool { false }

    override func mouseDown(with event: NSEvent) {
        guard let path = indexPathForItem(at: convert(event.locationInWindow, from: nil)) else { return }
        onClickItem?(path.item)
    }
}

/// 缩略图格子：选中时加白色描边，视频在中间显示播放标记。
final class ThumbnailItem: NSCollectionViewItem {
    static let identifier = NSUserInterfaceItemIdentifier("ThumbnailItem")
    private let playBadge = NSImageView()
    var url: URL?
    var isVideo = false {
        didSet { playBadge.isHidden = !isVideo }
    }
    var toolTip: String? {
        didSet { view.toolTip = toolTip }
    }

    var thumbnail: CGImage? {
        didSet { view.layer?.contents = thumbnail }
    }

    override func loadView() {
        let view = NSView()
        view.wantsLayer = true
        view.layer?.contentsGravity = .resizeAspect
        view.layer?.backgroundColor = NSColor(white: 0.16, alpha: 1).cgColor
        view.layer?.cornerRadius = 4
        view.layer?.masksToBounds = true
        view.layer?.borderColor = NSColor.white.cgColor

        let config = NSImage.SymbolConfiguration(pointSize: 18, weight: .bold)
        playBadge.image = NSImage(systemSymbolName: "play.circle.fill", accessibilityDescription: "视频")?
            .withSymbolConfiguration(config)
        playBadge.contentTintColor = NSColor(white: 1, alpha: 0.9)
        playBadge.isHidden = true
        playBadge.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(playBadge)
        NSLayoutConstraint.activate([
            playBadge.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            playBadge.centerYAnchor.constraint(equalTo: view.centerYAnchor),
        ])
        self.view = view
    }

    override var isSelected: Bool {
        didSet { view.layer?.borderWidth = isSelected ? 2 : 0 }
    }
}
