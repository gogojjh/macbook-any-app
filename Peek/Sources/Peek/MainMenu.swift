import AppKit

/// 代码构建的主菜单。每个快捷键都有对应的菜单项，方便查找。
enum MainMenu {
    static func make() -> NSMenu {
        let main = NSMenu()
        main.addItem(submenu("Peek", [
            item("关于 Peek", #selector(NSApplication.orderFrontStandardAboutPanel(_:))),
            .separator(),
            item("隐藏 Peek", #selector(NSApplication.hide(_:)), "h", [.command]),
            item("隐藏其他", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            item("全部显示", #selector(NSApplication.unhideAllApplications(_:))),
            .separator(),
            item("退出 Peek", #selector(NSApplication.terminate(_:)), "q", [.command]),
        ]))
        main.addItem(submenu("文件", [
            item("打开…", #selector(AppDelegate.openDocument(_:)), "o", [.command]),
            .separator(),
            item("重命名…", #selector(ViewerActions.renameImage(_:)), "\r", []),
            item("保存旋转和翻转", #selector(ViewerActions.saveTransform(_:)), "s", [.command]),
            item("在访达中显示", #selector(ViewerActions.revealInFinder(_:)), "r", [.command]),
            item("移到废纸篓", #selector(ViewerActions.moveToTrash(_:)), "\u{8}", [.command]),
            .separator(),
            item("关闭窗口", #selector(NSWindow.performClose(_:)), "w", [.command]),
        ]))
        main.addItem(submenu("编辑", [
            item("拷贝图片", #selector(ViewerActions.copy(_:)), "c", [.command]),
        ]))
        main.addItem(submenu("显示", gatesArrowKeys: true, [
            item("放大", #selector(ViewerActions.zoomIn(_:)), arrow(NSUpArrowFunctionKey), []),
            item("缩小", #selector(ViewerActions.zoomOut(_:)), arrow(NSDownArrowFunctionKey), []),
            item("适合窗口", #selector(ViewerActions.zoomToFit(_:)), "0", []),
            item("实际大小", #selector(ViewerActions.zoomToActualSize(_:)), "1", []),
            .separator(),
            item("顺时针旋转", #selector(ViewerActions.rotateClockwise(_:)), "r", []),
            item("逆时针旋转", #selector(ViewerActions.rotateCounterclockwise(_:)), "R", [.shift]),
            item("水平翻转", #selector(ViewerActions.flipHorizontal(_:)), "h", []),
            item("垂直翻转", #selector(ViewerActions.flipVertical(_:)), "v", []),
            .separator(),
            item("缩略图条", #selector(ViewerActions.toggleThumbnails(_:)), "t", []),
            item("信息面板", #selector(ViewerActions.toggleInfo(_:)), "i", []),
            .separator(),
            item("切换全屏", #selector(ViewerActions.toggleFullScreenMode(_:)), "f", []),
        ]))
        main.addItem(submenu("前往", gatesArrowKeys: true, [
            item("上一张", #selector(ViewerActions.showPrevious(_:)), arrow(NSLeftArrowFunctionKey), []),
            item("下一张", #selector(ViewerActions.showNext(_:)), arrow(NSRightArrowFunctionKey), []),
        ]))
        let windowItem = submenu("窗口", [
            item("最小化", #selector(NSWindow.performMiniaturize(_:)), "m", [.command]),
            item("缩放", #selector(NSWindow.performZoom(_:))),
        ])
        main.addItem(windowItem)
        NSApp.windowsMenu = windowItem.submenu
        return main
    }

    private static func submenu(_ title: String, gatesArrowKeys: Bool = false, _ items: [NSMenuItem]) -> NSMenuItem {
        let menu = gatesArrowKeys ? ArrowKeyGatedMenu(title: title) : NSMenu(title: title)
        items.forEach(menu.addItem)
        let holder = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        holder.submenu = menu
        return holder
    }

    private static func item(
        _ title: String, _ action: Selector, _ key: String = "", _ modifiers: NSEvent.ModifierFlags = [.command]
    ) -> NSMenuItem {
        let item = NSMenuItem(title: title, action: action, keyEquivalent: key)
        item.keyEquivalentModifierMask = modifiers
        return item
    }

    private static func arrow(_ key: Int) -> String {
        String(Character(UnicodeScalar(key)!))
    }
}

/// 带有不加修饰键的方向键快捷键的菜单。禁用的菜单项仍会吞掉匹配的按键，
/// 所以只有查看窗口是键窗口、且焦点不在文本输入里时，这些方向键才算菜单快捷键，
/// 否则交还给键窗口（例如重命名框里移动光标）。带 ⌘ 的快捷键不受影响。
/// （NSMenuDelegate 的 menuHasKeyEquivalent 返回 false 并不能阻止菜单继续匹配自己的菜单项，所以这里改写 performKeyEquivalent。）
final class ArrowKeyGatedMenu: NSMenu {
    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        if Self.isPlainArrow(event), !Self.viewerHasKeyboardFocus { return false }
        return super.performKeyEquivalent(with: event)
    }

    private static func isPlainArrow(_ event: NSEvent) -> Bool {
        guard event.type == .keyDown, event.modifierFlags.intersection([.command, .control, .option]).isEmpty else {
            return false
        }
        switch event.specialKey {
        case .leftArrow?, .rightArrow?, .upArrow?, .downArrow?: return true
        default: return false
        }
    }

    private static var viewerHasKeyboardFocus: Bool {
        guard let window = NSApp.keyWindow, window.windowController is ViewerWindowController else { return false }
        return !(window.firstResponder is NSText)
    }
}
