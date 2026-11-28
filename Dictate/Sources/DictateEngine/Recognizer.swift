import CSherpaOnnx
import Foundation

public enum RecognizerError: Error, Equatable {
    case modelMissing(String)
    case createFailed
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
            .appendingPathComponent("Library/Application Support/Dictate/models/\(modelName)").path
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
    public func recognize(samples: [Float], sampleRate: Int = 16000) -> String {
        let stream = SherpaOnnxCreateOfflineStream(handle)
        defer { SherpaOnnxDestroyOfflineStream(stream) }
        samples.withUnsafeBufferPointer {
            SherpaOnnxAcceptWaveformOffline(stream, Int32(sampleRate), $0.baseAddress, Int32($0.count))
        }
        SherpaOnnxDecodeOfflineStream(handle, stream)
        guard let result = SherpaOnnxGetOfflineStreamResult(stream) else { return "" }
        defer { SherpaOnnxDestroyOfflineRecognizerResult(result) }
        return result.pointee.text.map { String(cString: $0) } ?? ""
    }
}
