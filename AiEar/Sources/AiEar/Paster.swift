import AppKit

/// 借用剪贴板把文字写到当前光标处，之后恢复剪贴板原来的内容。
@MainActor
enum Paster {
    static func paste(_ text: String) {
        let pasteboard = NSPasteboard.general
        // 保存现有的全部内容（每一项的所有类型）。
        let saved: [NSPasteboardItem] = (pasteboard.pasteboardItems ?? []).map { item in
            let copy = NSPasteboardItem()
            for type in item.types {
                if let data = item.data(forType: type) { copy.setData(data, forType: type) }
            }
            return copy
        }

        pasteboard.clearContents()
        pasteboard.setString(text, forType: .string)
        // 标记为临时内容，剪贴板管理工具不会记录。
        pasteboard.setData(Data(), forType: NSPasteboard.PasteboardType("org.nspasteboard.TransientType"))
        let changeCount = pasteboard.changeCount

        postCommandV()

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
            // 这期间用户又复制了别的内容，就不去覆盖。
            guard pasteboard.changeCount == changeCount else { return }
            pasteboard.clearContents()
            if !saved.isEmpty { pasteboard.writeObjects(saved) }
        }
    }

    /// 写在自己发出的按键事件上，KeyMonitor 据此认出并放过，不把它当成用户按了别的键。
    static let syntheticMarker: Int64 = 0x4449_4354

    private static func postCommandV() {
        let source = CGEventSource(stateID: .combinedSessionState)
        let keyV: CGKeyCode = 9
        for isDown in [true, false] {
            let event = CGEvent(keyboardEventSource: source, virtualKey: keyV, keyDown: isDown)
            event?.flags = .maskCommand
            event?.setIntegerValueField(.eventSourceUserData, value: syntheticMarker)
            event?.post(tap: .cghidEventTap)
        }
    }
}
