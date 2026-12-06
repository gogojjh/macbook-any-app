import AiEarCore
import CSherpaOnnx
import CSherpaSafe
import Foundation

public enum RecognizerError: Error, Equatable {
    case modelMissing(String)
    case createFailed
    /// 识别时 onnxruntime 出错（例如一段录音太长）。附带错误信息。
    case decodeFailed(String)
}

/// X-ASR 离线识别器（zipformer transducer，普通话和英文，自带标点），封装 sherpa-onnx 的 C 接口。
/// 不是线程安全的，由 RecognitionService 在串行队列上使用。
public final class Recognizer {
    public static let modelName = "sherpa-onnx-x-asr-zipformer-transducer-zh-en-punct-int8-2026-06-03"
    static let modelFiles = [
        "encoder-epoch-99-avg-1.int8.onnx",
        "decoder-epoch-99-avg-1.onnx",
        "joiner-epoch-99-avg-1.int8.onnx",
        "tokens.txt",
    ]

    public static var defaultModelDirectory: String {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/AiEar/models/\(modelName)").path
    }

    public static func modelExists(at directory: String) -> Bool {
        modelFiles.allSatisfy { FileManager.default.fileExists(atPath: directory + "/" + $0) }
    }

    private let handle: OpaquePointer

    public init(modelDirectory: String = Recognizer.defaultModelDirectory, threads: Int = 2) throws {
        guard Self.modelExists(at: modelDirectory) else { throw RecognizerError.modelMissing(modelDirectory) }
        // 配置里的字符串由 C 侧在创建时复制，创建完就可以释放。
        var copies: [UnsafeMutablePointer<CChar>] = []
        defer { copies.forEach { free($0) } }
        func c(_ value: String) -> UnsafePointer<CChar> {
            let copy = strdup(value)!
            copies.append(copy)
            return UnsafePointer(copy)
        }
        let path = { (index: Int) in c(modelDirectory + "/" + Self.modelFiles[index]) }
        var config = SherpaOnnxOfflineRecognizerConfig()
        config.feat_config.sample_rate = 16000
        config.feat_config.feature_dim = 80
        config.model_config.transducer.encoder = path(0)
        config.model_config.transducer.decoder = path(1)
        config.model_config.transducer.joiner = path(2)
        config.model_config.tokens = path(3)
        config.model_config.num_threads = Int32(threads)
        config.model_config.provider = c("cpu")
        config.decoding_method = c("greedy_search")
        guard let handle = SherpaOnnxCreateOfflineRecognizer(&config) else { throw RecognizerError.createFailed }
        self.handle = handle
    }

    deinit {
        SherpaOnnxDestroyOfflineRecognizer(handle)
    }

    /// samples 是单声道浮点数，取值 -1...1。返回识别出的文字，没有内容时是空字符串。
    ///
    /// 模型一次最多处理约 40 秒，超过会出错，所以长录音先切成不超过 30 秒的几段，逐段识别后拼接。
    public func recognize(samples: [Float], sampleRate: Int = 16000) throws -> String {
        let parts = try LongAudioSplitter.ranges(samples, sampleRate: sampleRate).map {
            try recognizeChunk(Array(samples[$0]), sampleRate: sampleRate)
        }
        return TextJoiner.join(parts)
    }

    /// 不切段，直接识别一段录音。
    func recognizeChunk(_ samples: [Float], sampleRate: Int) throws -> String {
        let stream = SherpaOnnxCreateOfflineStream(handle)
        defer { SherpaOnnxDestroyOfflineStream(stream) }
        samples.withUnsafeBufferPointer {
            SherpaOnnxAcceptWaveformOffline(stream, Int32(sampleRate), $0.baseAddress, Int32($0.count))
        }
        var message = [CChar](repeating: 0, count: 512)
        guard AiEarSafeDecodeOfflineStream(UnsafeRawPointer(handle), UnsafeRawPointer(stream), &message, message.count) == 1 else {
            throw RecognizerError.decodeFailed(String(cString: message))
        }
        guard let result = SherpaOnnxGetOfflineStreamResult(stream) else { return "" }
        defer { SherpaOnnxDestroyOfflineRecognizerResult(result) }
        return result.pointee.text.map { String(cString: $0) } ?? ""
    }
}
