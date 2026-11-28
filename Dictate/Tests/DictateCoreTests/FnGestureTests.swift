import Testing
@testable import DictateCore

struct FnGestureTests {
    /// 依次送入事件，返回每一步的输出。
    func run(_ events: [FnGesture.Event]) -> (outputs: [FnGesture.Output], state: FnGesture.State) {
        var gesture = FnGesture()
        let outputs = events.map { gesture.handle($0) }
        return (outputs, gesture.state)
    }

    @Test func holdRecordsAndReleaseStops() {
        let (outputs, state) = run([.fnDown, .holdElapsed, .fnUp])
        #expect(outputs.map(\.action) == [.armTimer, .start, .stop])
        #expect(outputs.allSatisfy { !$0.swallow })
        #expect(state == .idle)
    }

    @Test func shortTapDoesNothing() {
        let (outputs, state) = run([.fnDown, .fnUp, .holdElapsed])
        #expect(outputs.map(\.action) == [.armTimer, .cancelTimer, .none])
        #expect(state == .idle)
    }

    @Test func otherKeyBeforeThresholdBlocks() {
        let (outputs, state) = run([.fnDown, .keyDown(isEscape: false), .holdElapsed, .fnUp])
        #expect(outputs.map(\.action) == [.armTimer, .cancelTimer, .none, .none])
        #expect(outputs.allSatisfy { !$0.swallow })
        #expect(state == .idle)
    }

    @Test func escapeBeforeThresholdIsNotSwallowed() {
        let (outputs, _) = run([.fnDown, .keyDown(isEscape: true)])
        #expect(outputs[1] == FnGesture.Output(.cancelTimer))
    }

    @Test func otherKeysDuringRecordingPassThrough() {
        let (outputs, state) = run([.fnDown, .holdElapsed, .keyDown(isEscape: false)])
        #expect(outputs[2] == FnGesture.Output(.none))
        #expect(state == .recording)
    }

    @Test func escapeCancelsAndIsSwallowed() {
        let (outputs, state) = run([.fnDown, .holdElapsed, .keyDown(isEscape: true), .keyDown(isEscape: true), .fnUp])
        #expect(outputs[2] == FnGesture.Output(.cancel, swallow: true))
        #expect(outputs[3] == FnGesture.Output(.none, swallow: true))
        #expect(outputs[4] == FnGesture.Output(.none))
        #expect(state == .idle)
    }

    @Test func repeatedFnDownIsIgnored() {
        let (outputs, state) = run([.fnDown, .fnDown, .holdElapsed, .fnDown])
        #expect(outputs.map(\.action) == [.armTimer, .none, .start, .none])
        #expect(state == .recording)
    }
}
