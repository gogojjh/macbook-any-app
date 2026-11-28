/// Fn 键手势的状态机：按住超过 holdThreshold 秒开始录音，松开结束，录音中按 Esc 取消。
/// 只做判断，不碰系统事件，便于测试。计时由调用方负责：收到 armTimer 就开始计时，到时送回 holdElapsed。
public struct FnGesture: Sendable {
    public enum State: Sendable, Equatable {
        case idle
        case pressed     // Fn 已按下，等待计时
        case blocked     // 计时期间按了别的键，这次不再触发
        case recording
        case cancelled   // 录音中按了 Esc，等待 Fn 松开
    }

    public enum Event: Sendable, Equatable {
        case fnDown
        case fnUp
        case keyDown(isEscape: Bool)
        case holdElapsed
    }

    public enum Action: Sendable, Equatable {
        case none
        case armTimer
        case cancelTimer
        case start
        case stop
        case cancel
    }

    public struct Output: Sendable, Equatable {
        public let action: Action
        /// 是否拦下这次按键事件，不传给当前程序。
        public let swallow: Bool

        public init(_ action: Action, swallow: Bool = false) {
            self.action = action
            self.swallow = swallow
        }
    }

    public static let holdThreshold = 0.3

    public private(set) var state: State = .idle

    public init() {}

    public mutating func handle(_ event: Event) -> Output {
        switch (state, event) {
        case (.idle, .fnDown):
            state = .pressed
            return Output(.armTimer)
        case (.pressed, .holdElapsed):
            state = .recording
            return Output(.start)
        case (.pressed, .keyDown):
            state = .blocked
            return Output(.cancelTimer)
        case (.pressed, .fnUp):
            state = .idle
            return Output(.cancelTimer)
        case (.blocked, .fnUp), (.cancelled, .fnUp):
            state = .idle
            return Output(.none)
        case (.recording, .fnUp):
            state = .idle
            return Output(.stop)
        case (.recording, .keyDown(isEscape: true)):
            state = .cancelled
            return Output(.cancel, swallow: true)
        case (.cancelled, .keyDown(isEscape: true)):
            // 按住 Esc 时的自动重复，同样拦下。
            return Output(.none, swallow: true)
        default:
            return Output(.none)
        }
    }
}
