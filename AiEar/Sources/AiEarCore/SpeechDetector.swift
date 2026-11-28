/// 判断录音里有没有人说话。没有说话时不送去识别，直接当作空结果。
public enum SpeechDetector {
    /// 按 30 毫秒一帧计算音量（均方根），任何一帧超过 threshold 就认为有人说话。
    /// 安静房间的底噪约 0.001～0.003，正常说话约 0.03～0.1。
    public static func hasSpeech(_ samples: [Float], sampleRate: Int = 16000, threshold: Float = 0.008) -> Bool {
        let frame = sampleRate * 30 / 1000
        guard frame > 0 else { return false }
        var start = 0
        while start < samples.count {
            let end = min(start + frame, samples.count)
            var sum: Float = 0
            for index in start..<end { sum += samples[index] * samples[index] }
            if (sum / Float(end - start)).squareRoot() > threshold { return true }
            start = end
        }
        return false
    }
}
