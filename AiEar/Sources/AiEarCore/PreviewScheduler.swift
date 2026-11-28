/// 决定录音期间下一段要预览识别的采样范围。
///
/// 有停顿切分点时优先定稿“当前段起点到切分点”，否则每多录一段时间就把
/// “当前段起点到现在”作为未定稿重新识别一次。每段最多只取最后 maxSeconds 秒。
public struct PreviewScheduler: Sendable {
    public enum Job: Equatable, Sendable {
        case commit(Range<Int>)
        case tentative(Range<Int>)
    }

    private let refreshSamples: Int
    private let maxSamples: Int
    private var segmentStart = 0
    private var pendingCut: Int?
    private var lastTentativeEnd = 0

    public init(sampleRate: Int = 16000, refreshInterval: Double = 0.3, maxSeconds: Double = 10) {
        refreshSamples = max(1, Int(Double(sampleRate) * refreshInterval))
        maxSamples = max(1, Int(Double(sampleRate) * maxSeconds))
    }

    /// 记下 PauseSegmenter 新给出的切分点。识别期间出现的多个切分点合并为一段。
    public mutating func addCut(_ cut: Int) {
        guard cut > segmentStart else { return }
        pendingCut = max(pendingCut ?? cut, cut)
    }

    /// 没有预览在识别时调用。recorded 是目前录到的采样数。返回下一段要识别的范围，没有就返回 nil。
    public mutating func nextJob(recorded: Int) -> Job? {
        if let cut = pendingCut {
            let range = capped(segmentStart..<cut)
            segmentStart = cut
            lastTentativeEnd = cut
            pendingCut = nil
            return .commit(range)
        }
        guard recorded - lastTentativeEnd >= refreshSamples, recorded > segmentStart else { return nil }
        lastTentativeEnd = recorded
        return .tentative(capped(segmentStart..<recorded))
    }

    private func capped(_ range: Range<Int>) -> Range<Int> {
        max(range.lowerBound, range.upperBound - maxSamples)..<range.upperBound
    }
}
