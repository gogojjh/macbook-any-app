import AppKit
import DictateCore

/// 用 CGEventTap 监听 Fn 和其他按键，转成 FnGesture 的事件。需要辅助功能权限。
@MainActor
final class KeyMonitor {
    /// 返回 true 表示拦下这个按键事件，不传给当前程序。
    private let handler: (FnGesture.Event) -> Bool
    private var tap: CFMachPort?
    private var fnIsDown = false

    private static let fnKeyCode: Int64 = 63
    private static let escapeKeyCode: Int64 = 53
    /// 带 🌐 的键盘按 Fn 时额外发出的按键事件，不算“别的键”。
    private static let globeKeyCode: Int64 = 179

    init(handler: @escaping (FnGesture.Event) -> Bool) {
        self.handler = handler
    }

    /// 开始监听。没有辅助功能权限时创建失败，返回 false。
    func start() -> Bool {
        if tap != nil { return true }
        let mask = CGEventMask(1 << CGEventType.flagsChanged.rawValue) | CGEventMask(1 << CGEventType.keyDown.rawValue)
        guard let tap = CGEvent.tapCreate(
            tap: .cgSessionEventTap,
            place: .headInsertEventTap,
            options: .defaultTap,
            eventsOfInterest: mask,
            callback: keyMonitorCallback,
            userInfo: Unmanaged.passUnretained(self).toOpaque()
        ) else { return false }
        let source = CFMachPortCreateRunLoopSource(nil, tap, 0)
        CFRunLoopAddSource(CFRunLoopGetMain(), source, .commonModes)
        CGEvent.tapEnable(tap: tap, enable: true)
        self.tap = tap
        return true
    }

    fileprivate func handle(type: CGEventType, event: CGEvent) -> Bool {
        switch type {
        case .tapDisabledByTimeout, .tapDisabledByUserInput:
            // 系统觉得处理太慢或用户输入时会停掉监听，重新打开。
            if let tap { CGEvent.tapEnable(tap: tap, enable: true) }
            // 停掉期间可能漏了 Fn 松开，按当前实际状态补上，免得一直停在录音中。
            if fnIsDown, !CGEventSource.flagsState(.combinedSessionState).contains(.maskSecondaryFn) {
                fnIsDown = false
                _ = handler(.fnUp)
            }
            return false
        case .flagsChanged:
            guard event.getIntegerValueField(.keyboardEventKeycode) == Self.fnKeyCode else { return false }
            let down = event.flags.contains(.maskSecondaryFn)
            guard down != fnIsDown else { return false }
            fnIsDown = down
            // Fn 本身从不拦下，短按时系统照常切换输入法。
            _ = handler(down ? .fnDown : .fnUp)
            return false
        case .keyDown:
            let keyCode = event.getIntegerValueField(.keyboardEventKeycode)
            if keyCode == Self.globeKeyCode { return false }
            // 自己粘贴时发出的 ⌘V 不算用户按键。
            if event.getIntegerValueField(.eventSourceUserData) == Paster.syntheticMarker { return false }
            return handler(.keyDown(isEscape: keyCode == Self.escapeKeyCode))
        default:
            return false
        }
    }
}

/// 事件监听加在主线程的 run loop 上，回调在主线程执行。
private func keyMonitorCallback(
    proxy: CGEventTapProxy, type: CGEventType, event: CGEvent, userInfo: UnsafeMutableRawPointer?
) -> Unmanaged<CGEvent>? {
    guard let userInfo else { return Unmanaged.passUnretained(event) }
    let monitor = Unmanaged<KeyMonitor>.fromOpaque(userInfo).takeUnretainedValue()
    let swallow = MainActor.assumeIsolated { monitor.handle(type: type, event: event) }
    return swallow ? nil : Unmanaged.passUnretained(event)
}
