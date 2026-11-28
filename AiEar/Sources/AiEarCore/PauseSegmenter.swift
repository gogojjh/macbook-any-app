/// 在说话的停顿处切段：当前段里出现过说话声，接着连续安静满 minPause 秒时，返回一个切分点。
/// 按 30 毫秒一帧计算音量（均方根），阈值和 SpeechDetector 相同。采样可以分批喂入，结果和一次喂入相同。
public struct PauseSegmenter {
    private let frame: Int
    private let threshold: Float
    private let pauseFrames: Int
    /// 不足一帧、留到下次计算的采样。
    private var leftover: [Float] = []
    /// 已经按帧算过的采样数，也就是下一帧在整段录音里的起点。
    private var consumed = 0
    private var heardSpeech = false
    private var silentFrames = 0

    public init(sampleRate: Int = 16000, threshold: Float = 0.008, minPause: Double = 0.5) {
        frame = max(1, sampleRate * 30 / 1000)
        self.threshold = threshold
        pauseFrames = max(1, Int((minPause * 1000 / 30).rounded(.up)))
    }

    /// 喂入新采样，返回这次新产生的切分点，单位是从录音开头算起的采样下标。
    public mutating func append(_ samples: [Float]) -> [Int] {
        leftover += samples
        var cuts: [Int] = []
        var start = 0
        while leftover.count - start >= frame {
            var sum: Float = 0
            for index in start..<(start + frame) { sum += leftover[index] * leftover[index] }
            start += frame
            consumed += frame
            if (sum / Float(frame)).squareRoot() > threshold {
                heardSpeech = true
                silentFrames = 0
            } else if heardSpeech {
                silentFrames += 1
                if silentFrames >= pauseFrames {
                    cuts.append(consumed)
                    heardSpeech = false
                    silentFrames = 0
                }
            }
        }
        leftover.removeFirst(start)
        return cuts
    }
}
