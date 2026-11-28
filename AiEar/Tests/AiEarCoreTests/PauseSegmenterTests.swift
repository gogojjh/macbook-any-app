import Foundation
import Testing
@testable import AiEarCore

struct PauseSegmenterTests {
    func sine(amplitude: Float = 0.05, seconds: Double) -> [Float] {
        (0..<Int(16000 * seconds)).map { amplitude * Float(sin(2 * Double.pi * 220 * Double($0) / 16000)) }
    }

    func silence(seconds: Double) -> [Float] {
        [Float](repeating: 0, count: Int(16000 * seconds))
    }

    @Test func silenceOnlyHasNoCut() {
        var segmenter = PauseSegmenter()
        #expect(segmenter.append(silence(seconds: 3)).isEmpty)
    }

    @Test func pauseAfterSpeechCutsOnce() {
        // 说话 1 秒（16000 个采样）。第 33 帧（15840..<16320）里还有说话声，从第 34 帧开始安静。
        // 安静满 17 帧（510 毫秒）是第 50 帧，切分点在它的末尾：51 × 480 = 24480。
        var segmenter = PauseSegmenter()
        let audio = sine(seconds: 1) + silence(seconds: 0.6) + sine(seconds: 0.5)
        #expect(segmenter.append(audio) == [24480])
    }

    @Test func shortPauseDoesNotCut() {
        var segmenter = PauseSegmenter()
        let audio = sine(seconds: 1) + silence(seconds: 0.4) + sine(seconds: 0.5)
        #expect(segmenter.append(audio).isEmpty)
    }

    @Test func longSilenceCutsOnlyOnce() {
        var segmenter = PauseSegmenter()
        #expect(segmenter.append(sine(seconds: 1) + silence(seconds: 3)) == [24480])
    }

    @Test func twoPausesCutTwice() {
        var segmenter = PauseSegmenter()
        let audio = sine(seconds: 1) + silence(seconds: 0.6) + sine(seconds: 1) + silence(seconds: 0.6)
        let cuts = segmenter.append(audio)
        #expect(cuts.count == 2)
        #expect(cuts.first == 24480)
    }

    @Test func chunkedInputGivesSameCuts() {
        let audio = sine(seconds: 1) + silence(seconds: 0.6) + sine(seconds: 1) + silence(seconds: 0.6)
        var whole = PauseSegmenter()
        let expected = whole.append(audio)

        var chunked = PauseSegmenter()
        var cuts: [Int] = []
        let sizes = [1, 479, 1000, 4096, 7]
        var start = 0
        var index = 0
        while start < audio.count {
            let end = min(start + sizes[index % sizes.count], audio.count)
            cuts += chunked.append(Array(audio[start..<end]))
            start = end
            index += 1
        }
        #expect(cuts == expected)
    }
}
