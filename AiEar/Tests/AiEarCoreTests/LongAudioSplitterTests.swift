import Testing
@testable import AiEarCore

/// 用小参数便于构造数据：采样率 1000，一帧 30 个采样，每段最多 3 秒（3000），在最后 1 秒（1000）里找切分点。
struct LongAudioSplitterTests {
    func split(_ samples: [Float]) -> [Range<Int>] {
        LongAudioSplitter.ranges(samples, sampleRate: 1000, maxSeconds: 3, searchSeconds: 1)
    }

    /// 一直在说话的信号。
    func loud(_ count: Int) -> [Float] {
        (0..<count).map { $0 % 2 == 0 ? 0.1 : -0.1 }
    }

    @Test func shortAudioIsOneRange() {
        #expect(split([]) == [])
        #expect(split(loud(2000)) == [0..<2000])
        #expect(split(loud(3000)) == [0..<3000])
    }

    @Test func longAudioIsCoveredByShortRanges() {
        let ranges = split(loud(10_000))
        #expect(ranges.count >= 4)
        #expect(ranges.first?.lowerBound == 0)
        #expect(ranges.last?.upperBound == 10_000)
        for (a, b) in zip(ranges, ranges.dropFirst()) { #expect(a.upperBound == b.lowerBound) }
        for range in ranges {
            #expect(range.count <= 3000)
            #expect(!range.isEmpty)
        }
    }

    @Test func cutsAtQuietPoint() {
        var samples = loud(5000)
        for index in 2400..<2490 { samples[index] = 0 }
        let ranges = split(samples)
        #expect(ranges.count == 2)
        let cut = ranges[0].upperBound
        #expect((2400...2490).contains(cut))
    }

    /// 默认参数：16 kHz，每段最多 30 秒。
    @Test func defaultLimitIsThirtySeconds() {
        let ranges = LongAudioSplitter.ranges(loud(16000 * 61))
        #expect(ranges.count == 3)
        #expect(ranges.allSatisfy { $0.count <= 16000 * 30 })
    }
}
