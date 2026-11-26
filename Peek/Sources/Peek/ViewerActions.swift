import AppKit

/// 菜单项和按键共用的动作。菜单项的 target 为 nil，
/// 沿响应链找到当前窗口的 ViewerWindowController（它是窗口的 delegate）。
@objc protocol ViewerActions {
    func showPrevious(_ sender: Any?)
    func showNext(_ sender: Any?)
    func zoomIn(_ sender: Any?)
    func zoomOut(_ sender: Any?)
    func zoomToFit(_ sender: Any?)
    func zoomToActualSize(_ sender: Any?)
    func toggleZoom(_ sender: Any?)
    func togglePlayPause(_ sender: Any?)
    func seekForward(_ sender: Any?)
    func seekBackward(_ sender: Any?)
    func rotateClockwise(_ sender: Any?)
    func rotateCounterclockwise(_ sender: Any?)
    func flipHorizontal(_ sender: Any?)
    func flipVertical(_ sender: Any?)
    func toggleThumbnails(_ sender: Any?)
    func toggleInfo(_ sender: Any?)
    func toggleFullScreenMode(_ sender: Any?)
    func moveToTrash(_ sender: Any?)
    func revealInFinder(_ sender: Any?)
    func copy(_ sender: Any?)
    func renameImage(_ sender: Any?)
    func saveTransform(_ sender: Any?)
}

/// 不带 ⌘、⌃、⌥ 的单键快捷键。菜单里也有同样的按键，这里是画布获得焦点时的兜底。
enum KeyCommands {
    static func action(for event: NSEvent) -> Selector? {
        let modifiers = event.modifierFlags.intersection([.command, .control, .option])
        guard modifiers.isEmpty else { return nil }
        if event.modifierFlags.contains(.shift) {
            switch event.specialKey {
            case .leftArrow?: return #selector(ViewerActions.seekBackward(_:))
            case .rightArrow?: return #selector(ViewerActions.seekForward(_:))
            default: break
            }
        }
        switch event.specialKey {
        case .leftArrow?: return #selector(ViewerActions.showPrevious(_:))
        case .rightArrow?: return #selector(ViewerActions.showNext(_:))
        case .upArrow?: return #selector(ViewerActions.zoomIn(_:))
        case .downArrow?: return #selector(ViewerActions.zoomOut(_:))
        case .carriageReturn?, .enter?: return #selector(ViewerActions.renameImage(_:))
        default: break
        }
        switch event.charactersIgnoringModifiers {
        case " ": return #selector(ViewerActions.togglePlayPause(_:))
        case "0": return #selector(ViewerActions.zoomToFit(_:))
        case "1": return #selector(ViewerActions.zoomToActualSize(_:))
        case "r": return #selector(ViewerActions.rotateClockwise(_:))
        case "R": return #selector(ViewerActions.rotateCounterclockwise(_:))
        case "h": return #selector(ViewerActions.flipHorizontal(_:))
        case "v": return #selector(ViewerActions.flipVertical(_:))
        case "t": return #selector(ViewerActions.toggleThumbnails(_:))
        case "i": return #selector(ViewerActions.toggleInfo(_:))
        case "f": return #selector(ViewerActions.toggleFullScreenMode(_:))
        default: return nil
        }
    }
}
