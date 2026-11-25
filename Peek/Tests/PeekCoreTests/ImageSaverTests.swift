import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import PeekCore

@Suite struct ImageSaverTests {
    private func orientation(of url: URL) -> Int {
        (readProperties(url)[kCGImagePropertyOrientation as String] as? NSNumber)?.intValue ?? 1
    }

    @Test func jpegRotationOnlyChangesTheOrientationTag() throws {
        let url = try makeTempDirectory().appendingPathComponent("a.jpg")
        try writeImage(redBlueImage(), to: url, type: .jpeg, properties: [
            kCGImagePropertyExifDictionary as String: [kCGImagePropertyExifISOSpeedRatings as String: [200]],
        ])
        try ImageSaver.save(ImageTransform.identity.rotatedClockwise(), to: url)

        #expect(orientation(of: url) == 6)
        let raw = try #require(readRawImage(url))
        #expect(raw.width == 4 && raw.height == 2)
        let exif = readProperties(url)[kCGImagePropertyExifDictionary as String] as? [String: Any]
        #expect((exif?[kCGImagePropertyExifISOSpeedRatings as String] as? [NSNumber])?.first == 200)
    }

    @Test func jpegCombinesWithTheExistingOrientation() throws {
        let url = try makeTempDirectory().appendingPathComponent("a.jpg")
        try writeImage(redBlueImage(), to: url, type: .jpeg, properties: [kCGImagePropertyOrientation as String: 6])
        try ImageSaver.save(ImageTransform.identity.rotatedCounterclockwise(), to: url)
        #expect(orientation(of: url) == 1)
    }

    @Test func pngIsReencodedWithRotatedPixels() throws {
        let url = try makeTempDirectory().appendingPathComponent("a.png")
        try writeImage(makeImage(width: 2, height: 1, pixels: [.red, .blue]), to: url, type: .png)
        try ImageSaver.save(ImageTransform.identity.rotatedClockwise(), to: url)

        let raw = try #require(readRawImage(url))
        #expect(raw.width == 1 && raw.height == 2)
        #expect(readPixels(raw) == [.red, .blue])
        #expect(orientation(of: url) == 1)
    }

    @Test func identityLeavesTheFileUntouched() throws {
        let url = try makeTempDirectory().appendingPathComponent("a.png")
        try writeImage(redBlueImage(), to: url, type: .png)
        let before = try Data(contentsOf: url)
        try ImageSaver.save(.identity, to: url)
        #expect(try Data(contentsOf: url) == before)
    }

    @Test func garbageThrowsAndIsLeftAlone() throws {
        let dir = try makeTempDirectory(files: ["bad.jpg"])
        let url = dir.appendingPathComponent("bad.jpg")
        #expect(throws: ImageSaveError.unreadable) {
            try ImageSaver.save(ImageTransform.identity.rotatedClockwise(), to: url)
        }
        #expect(try Data(contentsOf: url) == Data("x".utf8))
        #expect(try FileManager.default.contentsOfDirectory(atPath: dir.path) == ["bad.jpg"])
    }

    @Test(.enabled(if: (CGImageDestinationCopyTypeIdentifiers() as? [String] ?? []).contains(UTType.heic.identifier)))
    func heicRotationOnlyChangesTheOrientationTag() throws {
        let url = try makeTempDirectory().appendingPathComponent("a.heic")
        try writeImage(redBlueImage(width: 64, height: 32), to: url, type: .heic)
        try ImageSaver.save(ImageTransform.identity.rotatedClockwise(), to: url)
        #expect(orientation(of: url) == 6)
        let raw = try #require(readRawImage(url))
        #expect(raw.width == 64 && raw.height == 32)
    }

    @Test func animatedGifIsRefusedAndLeftUntouched() throws {
        let dir = try makeTempDirectory()
        let url = dir.appendingPathComponent("a.gif")
        let destination = try #require(CGImageDestinationCreateWithURL(url as CFURL, UTType.gif.identifier as CFString, 3, nil))
        // 帧内容必须互不相同，否则编码器可能合并帧。
        for color in [RGB.red, .blue, RGB(r: 0, g: 255, b: 0)] {
            CGImageDestinationAddImage(destination, makeImage(width: 2, height: 2, pixels: Array(repeating: color, count: 4)), nil)
        }
        #expect(CGImageDestinationFinalize(destination))
        let initial = try #require(CGImageSourceCreateWithURL(url as CFURL, nil))
        try #require(CGImageSourceGetCount(initial) == 3)
        let before = try Data(contentsOf: url)

        #expect(throws: ImageSaveError.unsupportedFormat) {
            try ImageSaver.save(ImageTransform.identity.rotatedClockwise(), to: url)
        }
        #expect(try Data(contentsOf: url) == before)
        let source = try #require(CGImageSourceCreateWithURL(url as CFURL, nil))
        #expect(CGImageSourceGetCount(source) == 3)
        let names = try FileManager.default.contentsOfDirectory(atPath: dir.path)
        #expect(names == ["a.gif"], "\(names)")
    }

    @Test func jpegWithAPngExtensionStillTakesTheLosslessPath() throws {
        let url = try makeTempDirectory().appendingPathComponent("a.png")
        try writeImage(redBlueImage(), to: url, type: .jpeg)
        try ImageSaver.save(ImageTransform.identity.rotatedClockwise(), to: url)

        #expect(orientation(of: url) == 6)
        let raw = try #require(readRawImage(url))
        #expect(raw.width == 4 && raw.height == 2)
    }
}
