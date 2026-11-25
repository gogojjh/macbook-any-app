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

        var decodedLongSide: Int { max(image.width, image.height) }
        var originalLongSide: Int { Int(max(pixelSize.width, pixelSize.height)) }
    }

    /// 普通加载和预加载使用的长边上限（像素），由窗口控制器按画布大小设置。
    var maxPixelSize = 2048

    private var cache: [URL: LoadedImage] = [:]
    private var waiting: [URL: [(LoadedImage?) -> Void]] = [:]
    private var wanted: Set<URL> = []
    private let queue = DispatchQueue(label: "peek.decode", qos: .userInitiated, attributes: .concurrent)

    func load(_ url: URL, completion: @escaping (LoadedImage?) -> Void) {
        if let hit = cache[url] { return completion(hit) }
        if waiting[url] != nil {
            waiting[url]?.append(completion)
            return
        }
        waiting[url] = [completion]
        let limit = maxPixelSize
        queue.async {
            let result = ImageLoader.decode(url, maxPixelSize: limit)
            DispatchQueue.main.async {
                if let result, self.wanted.contains(url) { self.cache[url] = result }
                let callbacks = self.waiting.removeValue(forKey: url) ?? []
                callbacks.forEach { $0(result) }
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

    func forget(_ url: URL) {
        cache[url] = nil
    }

    /// 按指定长边重新解码一张更清晰的版本，并替换缓存里的旧版本。
    func loadSharper(_ url: URL, maxPixelSize: Int, completion: @escaping (LoadedImage?) -> Void) {
        queue.async {
            let result = ImageLoader.decode(url, maxPixelSize: maxPixelSize)
            DispatchQueue.main.async {
                if let result, self.wanted.contains(url) { self.cache[url] = result }
                completion(result)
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
        return LoadedImage(image: image, pixelSize: CGSize(width: size.width, height: size.height))
    }
}
