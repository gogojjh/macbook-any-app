import Testing
@testable import AiEarCore

/// 默认参数：16 kHz，每 0.3 秒（4800 个采样）刷新一次，每次最多 10 秒（160000 个采样）。
struct PreviewSchedulerTests {
    @Test func refreshesEveryThirdOfASecond() {
        var scheduler = PreviewScheduler()
        #expect(scheduler.nextJob(recorded: 0) == nil)
        #expect(scheduler.nextJob(recorded: 4799) == nil)
        #expect(scheduler.nextJob(recorded: 4800) == .tentative(0..<4800))
        #expect(scheduler.nextJob(recorded: 9599) == nil)
        #expect(scheduler.nextJob(recorded: 9600) == .tentative(0..<9600))
    }

    @Test func cutCommitsBeforeRefreshing() {
        var scheduler = PreviewScheduler()
        #expect(scheduler.nextJob(recorded: 4800) == .tentative(0..<4800))
        scheduler.addCut(12000)
        #expect(scheduler.nextJob(recorded: 13000) == .commit(0..<12000))
        // 定稿后从切分点重新计时，未定稿范围从切分点开始。
        #expect(scheduler.nextJob(recorded: 16799) == nil)
        #expect(scheduler.nextJob(recorded: 16800) == .tentative(12000..<16800))
    }

    @Test func cutsWaitingTogetherAreMerged() {
        var scheduler = PreviewScheduler()
        scheduler.addCut(10000)
        scheduler.addCut(20000)
        #expect(scheduler.nextJob(recorded: 21000) == .commit(0..<20000))
        #expect(scheduler.nextJob(recorded: 21000) == nil)
    }

    @Test func longRangesKeepOnlyLastTenSeconds() {
        var scheduler = PreviewScheduler()
        #expect(scheduler.nextJob(recorded: 200_000) == .tentative(40_000..<200_000))
        scheduler.addCut(300_000)
        #expect(scheduler.nextJob(recorded: 300_000) == .commit(140_000..<300_000))
    }
}
