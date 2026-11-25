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
}
