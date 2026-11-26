import AppKit
import ImageIO
import PeekCore

/// 在后台解码图片，并缓存当前与相邻的几张。
/// 只解码到画布需要的分辨率，放大时再按需解码更清晰的版本，这样大图也不占太多内存。
/// 缓存和回调只在主线程访问。
final class ImageLoader {
    struct LoadedImage {
        /// 已按 EXIF 方向校正的图片，长边不超过解码时的上限。
        let image: CGImage
        /// 原图按方向校正后的像素尺寸。
        let pixelSize: CGSize
        /// 多帧的 GIF、APNG 或 WebP，需要逐帧播放。
        var isAnimated = false

        var decodedLongSide: Int { max(image.width, image.height) }
        var originalLongSide: Int { Int(max(pixelSize.width, pixelSize.height)) }
    }

    /// 普通加载和预加载使用的长边上限（像素），由窗口控制器按画布大小设置。
    var maxPixelSize = 2048

    /// 一次正在进行的普通解码，以及等它结果的回调。
    private final class Request {
        let generation: Int
        var callbacks: [(LoadedImage?) -> Void]

        init(generation: Int, callbacks: [(LoadedImage?) -> Void]) {
            self.generation = generation
            self.callbacks = callbacks
        }
    }

    private var cache: [URL: LoadedImage] = [:]
    private var waiting: [URL: Request] = [:]
    private var wanted: Set<URL> = []
    /// 每个文件的代数。forget(_:) 时加一，之前开始的解码结果作废（文件内容可能已经变了）。
    private var generations: [URL: Int] = [:]
    private let queue = DispatchQueue(label: "peek.decode", qos: .userInitiated, attributes: .concurrent)

    /// 解码完成后在主线程回调。解码开始后文件被 forget(_:) 过时，结果作废，回调收到 nil。
    func load(_ url: URL, completion: @escaping (LoadedImage?) -> Void) {
        if let hit = cache[url] { return completion(hit) }
        let generation = generations[url, default: 0]
        if let request = waiting[url], request.generation == generation {
            request.callbacks.append(completion)
            return
        }
        let request = Request(generation: generation, callbacks: [completion])
        waiting[url] = request
        let limit = maxPixelSize
        queue.async {
            let result = ImageLoader.decode(url, maxPixelSize: limit)
            DispatchQueue.main.async {
                if self.waiting[url] === request { self.waiting[url] = nil }
                let fresh = self.generations[url, default: 0] == generation ? result : nil
                if let fresh, self.wanted.contains(url) { self.cache[url] = fresh }
                request.callbacks.forEach { $0(fresh) }
            }
        }
    }

    func preload(_ urls: [URL]) {
        urls.forEach { load($0) { _ in } }
    }

    /// 只保留这些图片的缓存，其余立即释放。
    func keep(only urls: [URL]) {
        wanted = Set(urls)
        cache = cache.filter { wanted.contains($0.key) }
    }

    /// 丢掉缓存，并让正在进行的解码结果作废。
    func forget(_ url: URL) {
        cache[url] = nil
        generations[url, default: 0] += 1
    }

    /// 按指定长边重新解码一张更清晰的版本，并替换缓存里的旧版本。
    /// 和 load 一样，解码期间文件被 forget(_:) 过时回调收到 nil。
    func loadSharper(_ url: URL, maxPixelSize: Int, completion: @escaping (LoadedImage?) -> Void) {
        let generation = generations[url, default: 0]
        queue.async {
            let result = ImageLoader.decode(url, maxPixelSize: maxPixelSize)
            DispatchQueue.main.async {
                let fresh = self.generations[url, default: 0] == generation ? result : nil
                // 乱序完成时不让较小的版本替换缓存里更清晰的版本。
                if let fresh, self.wanted.contains(url),
                   fresh.decodedLongSide > (self.cache[url]?.decodedLongSide ?? 0) {
                    self.cache[url] = fresh
                }
                completion(fresh)
            }
        }
    }

    static func decode(_ url: URL, maxPixelSize: Int) -> LoadedImage? {
        let sourceOptions = [kCGImageSourceShouldCache: false] as CFDictionary
        guard let source = CGImageSourceCreateWithURL(url as CFURL, sourceOptions),
              let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [String: Any],
              let size = ImageMetadata(properties: properties, fileSize: nil).displayPixelSize
        else { return nil }
        let longSide = max(size.width, size.height)
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            // 在后台线程就完成解码，避免第一次绘制时卡住主线程。
            kCGImageSourceShouldCacheImmediately: true,
            kCGImageSourceThumbnailMaxPixelSize: min(maxPixelSize, longSide),
        ]
        guard let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else { return nil }
        let animated = SupportedTypes.mayBeAnimated(url) && CGImageSourceGetCount(source) > 1
        return LoadedImage(image: image, pixelSize: CGSize(width: size.width, height: size.height), isAnimated: animated)
    }
}
