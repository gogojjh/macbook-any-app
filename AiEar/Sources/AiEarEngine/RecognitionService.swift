import Foundation

/// 在后台串行队列上加载模型和识别。程序启动时加载，之后一直留在内存里。
public final class RecognitionService: @unchecked Sendable {
    private let queue = DispatchQueue(label: "local.aiear.recognition", qos: .userInitiated)
    private let modelDirectory: String
    // 只在 queue 上访问。
    private var recognizer: Recognizer?

    public init(modelDirectory: String = Recognizer.defaultModelDirectory) {
        self.modelDirectory = modelDirectory
    }

    public var modelExists: Bool { Recognizer.modelExists(at: modelDirectory) }

    /// 模型当前是否在内存里。会等正在进行的加载或识别结束，只给测试用，不要在主线程调用。
    var isLoaded: Bool { queue.sync { recognizer != nil } }

    /// 程序启动时调用，在后台加载模型。
    public func preload() {
        queue.async { _ = try? self.load() }
    }

    /// 模型还没加载（例如启动后马上就说话）时先加载再识别。
    public func recognize(_ samples: [Float]) async throws -> String {
        try await withCheckedThrowingContinuation { continuation in
            queue.async {
                do {
                    let recognizer = try self.load()
                    continuation.resume(returning: try recognizer.recognize(samples: samples))
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    private func load() throws -> Recognizer {
        if let recognizer { return recognizer }
        let loaded = try Recognizer(modelDirectory: modelDirectory)
        recognizer = loaded
        return loaded
    }
}
