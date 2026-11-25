import CoreGraphics

/// 旋转与翻转的组合：先按需水平镜像，再顺时针旋转 quarterTurns × 90°。
/// 八种组合与 EXIF 方向 1–8 一一对应。
public struct ImageTransform: Equatable, Sendable {
    /// 顺时针旋转的 90° 次数，取值 0…3。
    public let quarterTurns: Int
    /// 是否先做水平镜像。
    public let mirrored: Bool

    public static let identity = ImageTransform(quarterTurns: 0, mirrored: false)

    public init(quarterTurns: Int, mirrored: Bool) {
        self.quarterTurns = ((quarterTurns % 4) + 4) % 4
        self.mirrored = mirrored
    }

    /// 下标为 EXIF 方向值 1–8（下标 0 不用）。
    private static let exifTable: [ImageTransform] = [
        .identity,
        ImageTransform(quarterTurns: 0, mirrored: false), // 1
        ImageTransform(quarterTurns: 0, mirrored: true),  // 2
        ImageTransform(quarterTurns: 2, mirrored: false), // 3
        ImageTransform(quarterTurns: 2, mirrored: true),  // 4
        ImageTransform(quarterTurns: 3, mirrored: true),  // 5
        ImageTransform(quarterTurns: 1, mirrored: false), // 6
        ImageTransform(quarterTurns: 1, mirrored: true),  // 7
        ImageTransform(quarterTurns: 3, mirrored: false), // 8
    ]

    /// 无效的方向值按 1 处理。
    public init(exifOrientation: Int) {
        self = (1...8).contains(exifOrientation) ? ImageTransform.exifTable[exifOrientation] : .identity
    }

    public var exifOrientation: Int {
        ImageTransform.exifTable.indices.dropFirst().first { ImageTransform.exifTable[$0] == self } ?? 1
    }

    public var isIdentity: Bool { self == .identity }

    /// 旋转 90° 或 270° 时宽高互换。
    public var swapsDimensions: Bool { quarterTurns % 2 == 1 }

    public func rotatedClockwise() -> ImageTransform {
        ImageTransform(quarterTurns: quarterTurns + 1, mirrored: mirrored)
    }

    public func rotatedCounterclockwise() -> ImageTransform {
        ImageTransform(quarterTurns: quarterTurns + 3, mirrored: mirrored)
    }

    /// 对当前看到的画面做左右翻转。
    public func flippedHorizontally() -> ImageTransform {
        ImageTransform(quarterTurns: -quarterTurns, mirrored: !mirrored)
    }

    /// 对当前看到的画面做上下翻转。
    public func flippedVertically() -> ImageTransform {
        ImageTransform(quarterTurns: 2 - quarterTurns, mirrored: !mirrored)
    }

    /// 先做 base，再做 self，得到合成后的变换。
    public func applied(to base: ImageTransform) -> ImageTransform {
        let turns = quarterTurns + (mirrored ? -base.quarterTurns : base.quarterTurns)
        return ImageTransform(quarterTurns: turns, mirrored: mirrored != base.mirrored)
    }

    /// 生成变换后的新图片。像素逐一搬运，不做插值。
    public func apply(to image: CGImage) -> CGImage? {
        if isIdentity { return image }
        let width = swapsDimensions ? image.height : image.width
        let height = swapsDimensions ? image.width : image.height
        let space = image.colorSpace.flatMap { $0.model == .rgb ? $0 : nil }
            ?? CGColorSpace(name: CGColorSpace.sRGB)!
        guard let context = CGContext(
            data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
            space: space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { return nil }
        context.interpolationQuality = .none
        // CoreGraphics 的 y 轴朝上，所以屏幕上的顺时针在这里是负角度。
        let (c, s): (CGFloat, CGFloat) = [(1, 0), (0, -1), (-1, 0), (0, 1)][quarterTurns]
        context.translateBy(x: CGFloat(width) / 2, y: CGFloat(height) / 2)
        context.concatenate(CGAffineTransform(a: c, b: s, c: -s, d: c, tx: 0, ty: 0))
        if mirrored { context.scaleBy(x: -1, y: 1) }
        context.draw(image, in: CGRect(
            x: -CGFloat(image.width) / 2, y: -CGFloat(image.height) / 2,
            width: CGFloat(image.width), height: CGFloat(image.height)
        ))
        return context.makeImage()
    }
}
