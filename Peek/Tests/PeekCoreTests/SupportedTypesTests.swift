import Foundation
import Testing
@testable import PeekCore

@Suite struct SupportedTypesTests {
    @Test func recognizesImageExtensionsIgnoringCase() {
        #expect(SupportedTypes.isSupported(URL(fileURLWithPath: "/tmp/a.JPG")))
        #expect(SupportedTypes.isSupported(URL(fileURLWithPath: "/tmp/b.webp")))
        #expect(SupportedTypes.isSupported(URL(fileURLWithPath: "/tmp/c.HEIC")))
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
