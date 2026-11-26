import Testing
@testable import PeekCore

@Suite struct VideoInfoTests {
    @Test func formatsDurations() {
        #expect(VideoInfo.formatDuration(0.3) == "0:00")
        #expect(VideoInfo.formatDuration(65) == "1:05")
        #expect(VideoInfo.formatDuration(3723) == "1:02:03")
    }

    @Test func rowsSkipMissingValues() {
        let info = VideoInfo(pixelSize: PixelSize(width: 1920, height: 1080), duration: 90, fileSize: 2_500_000)
        #expect(info.displayRows(fileName: "a.mov") == [
            InfoRow(label: "文件名", value: "a.mov"),
            InfoRow(label: "尺寸", value: "1920 × 1080"),
            InfoRow(label: "时长", value: "1:30"),
            InfoRow(label: "文件大小", value: "2.5 MB"),
        ])
        #expect(VideoInfo(duration: .nan).displayRows(fileName: "b.mp4") == [InfoRow(label: "文件名", value: "b.mp4")])
    }
}
