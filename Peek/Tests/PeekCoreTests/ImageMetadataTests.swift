import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import PeekCore

@Suite struct ImageMetadataTests {
    @Test func formatsFileSizesInBase1000() {
        #expect(ImageMetadata.formatFileSize(512) == "512 B")
        #expect(ImageMetadata.formatFileSize(2_500) == "2.5 KB")
        #expect(ImageMetadata.formatFileSize(3_400_000) == "3.4 MB")
        #expect(ImageMetadata.formatFileSize(1_200_000_000) == "1.2 GB")
    }

    @Test func formatsExifDates() {
        #expect(ImageMetadata.formatDate("2024:05:01 12:30:45") == "2024-05-01 12:30")
        #expect(ImageMetadata.formatDate("garbage") == "garbage")
    }

    @Test func formatsExposureTimes() {
        #expect(ImageMetadata.formatExposure(0.004) == "1/250 s")
        #expect(ImageMetadata.formatExposure(1.0 / 60) == "1/60 s")
        #expect(ImageMetadata.formatExposure(2) == "2 s")
        #expect(ImageMetadata.formatExposure(1.5) == "1.5 s")
    }

    @Test func buildsRowsFromProperties() {
        let properties: [String: Any] = [
            kCGImagePropertyPixelWidth as String: 4032,
            kCGImagePropertyPixelHeight as String: 3024,
            kCGImagePropertyOrientation as String: 6,
            kCGImagePropertyExifDictionary as String: [
                kCGImagePropertyExifDateTimeOriginal as String: "2024:05:01 12:30:45",
                kCGImagePropertyExifFNumber as String: 1.8,
                kCGImagePropertyExifExposureTime as String: 0.004,
                kCGImagePropertyExifISOSpeedRatings as String: [100],
                kCGImagePropertyExifFocalLength as String: 4.25,
            ],
            kCGImagePropertyTIFFDictionary as String: [kCGImagePropertyTIFFModel as String: "iPhone 15 Pro "],
        ]
        let rows = ImageMetadata(properties: properties, fileSize: 2_500_000).displayRows(fileName: "IMG.HEIC")
        #expect(rows == [
            InfoRow(label: "文件名", value: "IMG.HEIC"),
            InfoRow(label: "尺寸", value: "3024 × 4032"),
            InfoRow(label: "文件大小", value: "2.5 MB"),
            InfoRow(label: "拍摄时间", value: "2024-05-01 12:30"),
            InfoRow(label: "相机", value: "iPhone 15 Pro"),
            InfoRow(label: "光圈", value: "f/1.8"),
            InfoRow(label: "快门", value: "1/250 s"),
            InfoRow(label: "ISO", value: "100"),
            InfoRow(label: "焦距", value: "4.25 mm"),
        ])
    }

    @Test func omitsMissingFields() {
        let rows = ImageMetadata(properties: [:], fileSize: nil).displayRows(fileName: "a.png")
        #expect(rows == [InfoRow(label: "文件名", value: "a.png")])
    }

    @Test func readsARealJpeg() throws {
        let dir = try makeTempDirectory()
        let url = dir.appendingPathComponent("photo.jpg")
        try writeImage(redBlueImage(), to: url, type: .jpeg, properties: [
            kCGImagePropertyExifDictionary as String: [
                kCGImagePropertyExifDateTimeOriginal as String: "2023:12:24 18:05:00",
                kCGImagePropertyExifISOSpeedRatings as String: [400],
            ],
        ])
        let metadata = try #require(ImageMetadata.read(from: url))
        #expect(metadata.displayPixelSize == PixelSize(width: 4, height: 2))
        #expect(metadata.dateTaken == "2023:12:24 18:05:00")
        #expect(metadata.iso == 400)
        #expect((metadata.fileSize ?? 0) > 0)
    }

    @Test func returnsNilForNonImages() throws {
        let dir = try makeTempDirectory(files: ["fake.jpg"])
        #expect(ImageMetadata.read(from: dir.appendingPathComponent("fake.jpg")) == nil)
    }
}
