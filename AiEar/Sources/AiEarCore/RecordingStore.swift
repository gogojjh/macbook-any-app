import Foundation

/// 把录音和识别结果存到磁盘，程序中途退出时不丢。
///
/// - `recording.f32`：录音时不断追加的采样（32 位浮点，小端）。识别完成、取消或没有说话时删除，
///   只有程序中途退出才会留下，下次启动时恢复。
/// - `last-result.txt`：最近一次识别结果，重启后仍可从菜单再次粘贴。
///
/// 两个文件都只保留 `retention`（24 小时），按文件修改时间计算，过期的读取时当作没有并删除。
public final class RecordingStore: @unchecked Sendable {
    public static let recordingName = "recording.f32"
    public static let resultName = "last-result.txt"
    public static let retention: TimeInterval = 24 * 60 * 60

    public let directory: URL
    private var recordingFile: URL { directory.appendingPathComponent(Self.recordingName) }
    private var resultFile: URL { directory.appendingPathComponent(Self.resultName) }
    private var handle: FileHandle?
    private let lock = NSLock()

    public init(directory: URL) {
        self.directory = directory
    }

    /// 默认位置：~/Library/Application Support/AiEar/
    public static func standard() -> RecordingStore {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        return RecordingStore(directory: base.appendingPathComponent("AiEar"))
    }

    /// 开始一次新录音：清空录音文件。
    public func begin() throws {
        lock.lock()
        defer { lock.unlock() }
        try? handle?.close()
        handle = nil
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try Data().write(to: recordingFile)
        handle = try FileHandle(forWritingTo: recordingFile)
    }

    /// 追加新采样。没有调用 begin 或写入失败时忽略，不影响录音本身。
    public func append(_ samples: [Float]) {
        guard !samples.isEmpty else { return }
        let data = samples.map { $0.bitPattern.littleEndian }.withUnsafeBytes { Data($0) }
        lock.lock()
        defer { lock.unlock() }
        guard let handle else { return }
        do {
            try handle.seekToEnd()
            try handle.write(contentsOf: data)
        } catch {
            try? handle.close()
            self.handle = nil
        }
    }

    /// 录音已处理完（识别完成、取消或没有说话），删除录音文件。
    public func discardRecording() {
        lock.lock()
        defer { lock.unlock() }
        try? handle?.close()
        handle = nil
        try? FileManager.default.removeItem(at: recordingFile)
    }

    /// 上次中途退出留下的录音。没有、为空或已过期时返回 nil。
    public func leftoverRecording(now: Date = Date()) -> [Float]? {
        guard !removeIfExpired(recordingFile, now: now),
              let data = try? Data(contentsOf: recordingFile) else { return nil }
        let count = data.count / MemoryLayout<UInt32>.size
        guard count > 0 else { return nil }
        return data.withUnsafeBytes { raw in
            (0..<count).map { index in
                Float(bitPattern: UInt32(littleEndian: raw.loadUnaligned(
                    fromByteOffset: index * MemoryLayout<UInt32>.size, as: UInt32.self)))
            }
        }
    }

    public func saveResult(_ text: String) {
        try? FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try? text.write(to: resultFile, atomically: true, encoding: .utf8)
    }

    /// 最近一次识别结果。没有或已过期时返回 nil。
    public func loadResult(now: Date = Date()) -> String? {
        guard !removeIfExpired(resultFile, now: now),
              let text = try? String(contentsOf: resultFile, encoding: .utf8),
              !text.isEmpty else { return nil }
        return text
    }

    /// 删除过期文件。keepRecording 为真（正在录音或识别）时不动录音文件。
    public func cleanup(now: Date = Date(), keepRecording: Bool) {
        removeIfExpired(resultFile, now: now)
        if !keepRecording {
            lock.lock()
            defer { lock.unlock() }
            if removeIfExpired(recordingFile, now: now) {
                try? handle?.close()
                handle = nil
            }
        }
    }

    /// 文件已过期时删除它并返回真。
    @discardableResult
    private func removeIfExpired(_ file: URL, now: Date) -> Bool {
        guard let modified = (try? FileManager.default.attributesOfItem(atPath: file.path))?[.modificationDate] as? Date,
              now.timeIntervalSince(modified) > Self.retention else { return false }
        try? FileManager.default.removeItem(at: file)
        return true
    }
}
