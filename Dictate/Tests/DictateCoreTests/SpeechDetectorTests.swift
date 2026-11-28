import Foundation
import Testing
@testable import DictateCore

struct SpeechDetectorTests {
    func sine(amplitude: Float, seconds: Double = 1) -> [Float] {
        (0..<Int(16000 * seconds)).map { amplitude * Float(sin(2 * Double.pi * 220 * Double($0) / 16000)) }
    }

    @Test func silenceAndNoiseFloorAreNotSpeech() {
        #expect(!SpeechDetector.hasSpeech([Float](repeating: 0, count: 16000)))
        #expect(!SpeechDetector.hasSpeech(sine(amplitude: 0.004)))
        #expect(!SpeechDetector.hasSpeech([]))
    }

    @Test func normalVoiceLevelIsSpeech() {
        #expect(SpeechDetector.hasSpeech(sine(amplitude: 0.05)))
    }

    @Test func shortLoudPartIsEnough() {
        let samples = [Float](repeating: 0, count: 16000) + sine(amplitude: 0.05, seconds: 0.1)
        #expect(SpeechDetector.hasSpeech(samples))
    }
}
