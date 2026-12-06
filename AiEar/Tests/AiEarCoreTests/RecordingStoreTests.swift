import Foundation
import Testing
@testable import AiEarCore

struct RecordingStoreTests {
    let directory = FileManager.default.temporaryDirectory
        .appendingPathComponent("AiEarStoreTests-\(UUID().uuidString)")

    var recordingFile: URL { directory.appendingPathComponent(RecordingStore.recordingName) }
    var resultFile: URL { directory.appendingPathComponent(RecordingStore.resultName) }
    let later = Date().addingTimeInterval(RecordingStore.retention + 60)

    @Test func appendedSamplesCanBeRecovered() throws {
        let store = RecordingStore(directory: directory)
        try store.begin()
        store.append([0.1, -0.2])
        store.append([])
        store.append([0.3])
        // 模拟程序中途退出：不调用 discardRecording，换一个新实例读取。
        let recovered = RecordingStore(directory: directory).leftoverRecording()
        #expect(recovered == [0.1, -0.2, 0.3])
    }

    @Test func beginStartsEmpty() throws {
        let store = RecordingStore(directory: directory)
        try store.begin()
        store.append([0.5])
        try store.begin()
        store.append([0.25])
        #expect(RecordingStore(directory: directory).leftoverRecording() == [0.25])
    }

    @Test func discardDeletesRecording() throws {
        let store = RecordingStore(directory: directory)
        try store.begin()
        store.append([0.1])
        store.discardRecording()
        #expect(!FileManager.default.fileExists(atPath: recordingFile.path))
        #expect(store.leftoverRecording() == nil)
    }

    @Test func emptyOrPartialRecording() throws {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try Data().write(to: recordingFile)
        #expect(RecordingStore(directory: directory).leftoverRecording() == nil)
        // 最后一个采样只写了一半时忽略它。
        var data = [Float(0.5)].withUnsafeBytes { Data($0) }
        data.append(contentsOf: [1, 2])
        try data.write(to: recordingFile)
        #expect(RecordingStore(directory: directory).leftoverRecording() == [0.5])
    }

    @Test func resultIsSavedAndLoaded() {
        let store = RecordingStore(directory: directory)
        #expect(store.loadResult() == nil)
        store.saveResult("你好")
        store.saveResult("今天天气不错。")
        #expect(RecordingStore(directory: directory).loadResult() == "今天天气不错。")
    }

    @Test func expiredFilesAreDeleted() throws {
        let store = RecordingStore(directory: directory)
        try store.begin()
        store.append([0.1])
        store.saveResult("你好")
        // 没过期时清理不删。
        store.cleanup(keepRecording: false)
        #expect(FileManager.default.fileExists(atPath: recordingFile.path))
        #expect(FileManager.default.fileExists(atPath: resultFile.path))
        // 正在录音时不删录音文件。
        store.cleanup(now: later, keepRecording: true)
        #expect(FileManager.default.fileExists(atPath: recordingFile.path))
        #expect(!FileManager.default.fileExists(atPath: resultFile.path))
        store.cleanup(now: later, keepRecording: false)
        #expect(!FileManager.default.fileExists(atPath: recordingFile.path))
    }

    @Test func expiredFilesAreNotLoaded() throws {
        let store = RecordingStore(directory: directory)
        try store.begin()
        store.append([0.1])
        store.saveResult("你好")
        #expect(store.leftoverRecording(now: later) == nil)
        #expect(store.loadResult(now: later) == nil)
        #expect(!FileManager.default.fileExists(atPath: recordingFile.path))
        #expect(!FileManager.default.fileExists(atPath: resultFile.path))
    }
}
