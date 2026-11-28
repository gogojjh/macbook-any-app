import Carbon
import Foundation

/// 按住 Fn 再松开时系统可能切换输入法。按下时记下当前输入法，录音结束后如果被切换了就切回去。
@MainActor
final class InputSourceKeeper {
    private var saved: TISInputSource?

    func save() {
        saved = TISCopyCurrentKeyboardInputSource().takeRetainedValue()
    }

    /// 短按 Fn 是用户要切换输入法，不恢复。
    func discard() {
        saved = nil
    }

    /// 0.3 秒后（等系统的切换完成）检查，被切换了就切回去。
    func restoreSoon() {
        guard let saved else { return }
        self.saved = nil
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
            let current = TISCopyCurrentKeyboardInputSource().takeRetainedValue()
            if !CFEqual(current, saved) {
                TISSelectInputSource(saved)
            }
        }
    }
}
