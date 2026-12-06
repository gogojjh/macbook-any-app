/// 把长录音切成几段分别识别。识别模型一次最多只能处理约 40 秒，超过会出错。
///
/// 每段不超过 maxSeconds 秒。切分点选在每段最后 searchSeconds 秒里最安静的 30 毫秒处，尽量不切断词语。
public enum LongAudioSplitter {
    public static func ranges(_ samples: [Float], sampleRate: Int = 16000,
                              maxSeconds: Double = 30, searchSeconds: Double = 10) -> [Range<Int>] {
        let maxSamples = max(1, Int(Double(sampleRate) * maxSeconds))
        let searchSamples = min(maxSamples, max(1, Int(Double(sampleRate) * searchSeconds)))
        let frame = max(1, sampleRate * 30 / 1000)
        var ranges: [Range<Int>] = []
        var start = 0
        while samples.count - start > maxSamples {
            let end = start + maxSamples
            var cut = end
            var quietest = Float.infinity
            var frameStart = end - searchSamples
            while frameStart + frame <= end {
                var sum: Float = 0
                for index in frameStart..<(frameStart + frame) { sum += samples[index] * samples[index] }
                if sum < quietest {
                    quietest = sum
                    cut = frameStart + frame / 2
                }
                frameStart += frame
            }
            cut = min(end, max(start + 1, cut))
            ranges.append(start..<cut)
            start = cut
        }
        if start < samples.count { ranges.append(start..<samples.count) }
        return ranges
    }
}
