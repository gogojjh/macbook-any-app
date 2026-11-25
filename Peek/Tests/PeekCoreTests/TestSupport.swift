import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// 测试用的像素颜色，只比较 RGB。
struct RGB: Equatable, CustomStringConvertible {
    var r: UInt8
    var g: UInt8
    var b: UInt8
    var description: String { "(\(r),\(g),\(b))" }

    static let red = RGB(r: 255, g: 0, b: 0)
    static let blue = RGB(r: 0, g: 0, b: 255)
}

/// 新建一个空的临时目录，并在其中创建给定名字的文件，文件内容随意。
func makeTempDirectory(files: [String] = []) throws -> URL {
    let directory = FileManager.default.temporaryDirectory
        .appendingPathComponent("PeekTests-\(UUID().uuidString)", isDirectory: true)
    try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
    for name in files {
        try Data("x".utf8).write(to: directory.appendingPathComponent(name))
    }
    return directory
}

/// 按行（从上到下）给出像素，生成一张 CGImage。
func makeImage(width: Int, height: Int, pixels: [RGB]) -> CGImage {
    precondition(pixels.count == width * height)
    var bytes: [UInt8] = []
    for pixel in pixels { bytes += [pixel.r, pixel.g, pixel.b, 255] }
    let provider = CGDataProvider(data: Data(bytes) as CFData)!
    return CGImage(
        width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32,
        bytesPerRow: width * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
        bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
        provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent
    )!
}

/// 读出图片的全部像素，按行从上到下排列。
func readPixels(_ image: CGImage) -> [RGB] {
    let width = image.width, height = image.height
    var bytes = [UInt8](repeating: 0, count: width * height * 4)
    bytes.withUnsafeMutableBytes { buffer in
        let context = CGContext(
            data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8,
            bytesPerRow: width * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        )!
        context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
    }
    return stride(from: 0, to: bytes.count, by: 4).map {
        RGB(r: bytes[$0], g: bytes[$0 + 1], b: bytes[$0 + 2])
    }
}

/// 把图片写成指定格式的文件，可附带 ImageIO 属性（EXIF、方向等）。
func writeImage(_ image: CGImage, to url: URL, type: UTType, properties: [String: Any] = [:]) throws {
    guard let destination = CGImageDestinationCreateWithURL(url as CFURL, type.identifier as CFString, 1, nil) else {
        throw CocoaError(.fileWriteUnknown)
    }
    CGImageDestinationAddImage(destination, image, properties as CFDictionary)
    guard CGImageDestinationFinalize(destination) else { throw CocoaError(.fileWriteUnknown) }
}

/// 读取文件第一帧的属性字典。
func readProperties(_ url: URL) -> [String: Any] {
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else { return [:] }
    return CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [String: Any] ?? [:]
}

/// 解码文件中未经方向校正的原始像素。
func readRawImage(_ url: URL) -> CGImage? {
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else { return nil }
    return CGImageSourceCreateImageAtIndex(source, 0, nil)
}

/// 一张 4×2 的测试图，左半红、右半蓝。
func redBlueImage(width: Int = 4, height: Int = 2) -> CGImage {
    var pixels: [RGB] = []
    for _ in 0..<height {
        for x in 0..<width { pixels.append(x < width / 2 ? .red : .blue) }
    }
    return makeImage(width: width, height: height, pixels: pixels)
}
