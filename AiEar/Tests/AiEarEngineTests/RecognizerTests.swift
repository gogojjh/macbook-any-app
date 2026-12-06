import CSherpaOnnx
import AiEarCore
import Foundation
import Testing
@testable import AiEarEngine

// 可以用环境变量 AIEAR_MODEL_DIR 指定别的模型目录。
let modelDirectory = ProcessInfo.processInfo.environment["AIEAR_MODEL_DIR"] ?? Recognizer.defaultModelDirectory

/// 读取模型自带的示例录音 test_wavs/0.wav～3.wav（16 kHz 单声道，普通话夹英文）。
func testWave(_ name: String) throws -> [Float] {
    let wave = try #require(SherpaOnnxReadWave(modelDirectory + "/test_wavs/\(name).wav"))
    defer { SherpaOnnxFreeWave(wave) }
    #expect(wave.pointee.sample_rate == 16000)
    return Array(UnsafeBufferPointer(start: wave.pointee.samples, count: Int(wave.pointee.num_samples)))
}

@Suite(.enabled(if: Recognizer.modelExists(at: modelDirectory), "没有模型，先运行 scripts/fetch-deps.sh"))
struct RecognizerTests {
    @Test func mandarinWithEnglishAndPunctuation() throws {
        let text = try Recognizer(modelDirectory: modelDirectory).recognize(samples: testWave("0"))
        #expect(text.contains("Monday"))
        #expect(text.contains("星期三"))
        #expect(text.hasSuffix("。"))
    }

    @Test func englishWordInsideMandarin() throws {
        let text = try Recognizer(modelDirectory: modelDirectory).recognize(samples: testWave("2"))
        #expect(text.contains("frequently"))
        #expect(text.contains("频繁"))
    }

    @Test func silenceGivesEmptyText() throws {
        let text = try Recognizer(modelDirectory: modelDirectory).recognize(samples: [Float](repeating: 0, count: 32000))
        #expect(text.trimmingCharacters(in: .whitespaces).isEmpty)
    }

    /// 把示例录音接起来，凑够 seconds 秒。
    func longWave(seconds: Int) throws -> [Float] {
        let clips = try ["0", "1", "2", "3"].map { try testWave($0) }
        var samples: [Float] = []
        while samples.count < seconds * 16000 {
            for clip in clips { samples += clip + [Float](repeating: 0, count: 8000) }
        }
        return samples
    }

    /// 原来超过约 40 秒的录音会让 onnxruntime 抛异常，程序直接退出。
    @Test func longRecordingIsRecognizedInChunks() throws {
        let text = try Recognizer(modelDirectory: modelDirectory).recognize(samples: longWave(seconds: 70))
        #expect(text.components(separatedBy: "Monday").count >= 3)
        #expect(text.contains("frequently"))
    }

    /// 不切段直接识别超长录音时，错误被接住变成 decodeFailed，而不是让程序退出。
    @Test func decodeErrorIsCaught() throws {
        let recognizer = try Recognizer(modelDirectory: modelDirectory)
        #expect(throws: RecognizerError.self) {
            try recognizer.recognizeChunk(try longWave(seconds: 60), sampleRate: 16000)
        }
        // 出错后识别器还能继续用。
        #expect(try recognizer.recognize(samples: testWave("0")).contains("Monday"))
    }

    @Test func sampleRecordingsPassSpeechDetector() throws {
        for name in ["0", "1", "2", "3"] {
            #expect(SpeechDetector.hasSpeech(try testWave(name)), "\(name).wav")
        }
    }

    @Test func missingModelThrows() {
        #expect(throws: RecognizerError.modelMissing("/nonexistent")) {
            try Recognizer(modelDirectory: "/nonexistent")
        }
    }

    @Test func servicePreloadsAndReuses() async throws {
        let service = RecognitionService(modelDirectory: modelDirectory)
        #expect(!service.isLoaded)
        service.preload()
        #expect(service.isLoaded)
        let first = try await service.recognize(try testWave("0"))
        #expect(first.contains("Monday"))
        let second = try await service.recognize(try testWave("2"))
        #expect(second.contains("frequently"))
        #expect(service.isLoaded)
    }
}
