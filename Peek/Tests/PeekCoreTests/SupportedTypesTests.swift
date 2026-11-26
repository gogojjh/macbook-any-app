import Foundation
import Testing
@testable import PeekCore

@Suite struct SupportedTypesTests {
    @Test func recognizesImageExtensionsIgnoringCase() {
        #expect(SupportedTypes.isSupported(URL(fileURLWithPath: "/tmp/a.JPG")))
        #expect(SupportedTypes.isSupported(URL(fileURLWithPath: "/tmp/b.webp")))
        #expect(SupportedTypes.isSupported(URL(fileURLWithPath: "/tmp/c.HEIC")))
    }

    @Test func recognizesVideos() {
        let video = URL(fileURLWithPath: "/tmp/clip.MOV")
        #expect(SupportedTypes.isSupported(video))
        #expect(SupportedTypes.isVideo(video))
        #expect(SupportedTypes.isVideo(URL(fileURLWithPath: "/tmp/clip.mp4")))
        #expect(SupportedTypes.isVideo(URL(fileURLWithPath: "/tmp/clip.m4v")))
        #expect(!SupportedTypes.isVideo(URL(fileURLWithPath: "/tmp/a.gif")))
        #expect(!SupportedTypes.isSupported(URL(fileURLWithPath: "/tmp/clip.mkv")))
    }

    @Test func onlyGifPngWebpMayBeAnimated() {
        #expect(SupportedTypes.mayBeAnimated(URL(fileURLWithPath: "/tmp/a.GIF")))
        #expect(SupportedTypes.mayBeAnimated(URL(fileURLWithPath: "/tmp/a.png")))
        #expect(!SupportedTypes.mayBeAnimated(URL(fileURLWithPath: "/tmp/a.heic")))
    }

    @Test func rejectsOtherFiles() {
        #expect(!SupportedTypes.isSupported(URL(fileURLWithPath: "/tmp/notes.txt")))
        #expect(!SupportedTypes.isSupported(URL(fileURLWithPath: "/tmp/raw.dng")))
        #expect(!SupportedTypes.isSupported(URL(fileURLWithPath: "/tmp/noext")))
    }

    @Test func losslessOrientationOnlyForJpegHeicTiff() {
        #expect(SupportedTypes.supportsLosslessOrientation(URL(fileURLWithPath: "/tmp/a.jpeg")))
        #expect(SupportedTypes.supportsLosslessOrientation(URL(fileURLWithPath: "/tmp/a.heic")))
        #expect(SupportedTypes.supportsLosslessOrientation(URL(fileURLWithPath: "/tmp/a.tif")))
        #expect(!SupportedTypes.supportsLosslessOrientation(URL(fileURLWithPath: "/tmp/a.png")))
        #expect(!SupportedTypes.supportsLosslessOrientation(URL(fileURLWithPath: "/tmp/a.webp")))
    }
}
