import AppKit
import PeekCore

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var controllers: [ViewerWindowController] = []

    func applicationWillFinishLaunching(_ notification: Notification) {
        NSApp.mainMenu = MainMenu.make()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        // 从访达双击图片启动时，application(_:open:) 会先于这里被调用，窗口已经存在。
        if controllers.isEmpty { makeViewer().showWindow(nil) }
        NSApp.activate()
    }

    /// 每个文件夹一个窗口：同一文件夹的多张图片只开一个窗口并显示第一张，
    /// 文件夹已经有窗口时把它带到前面并切到请求的图片。
    func application(_ application: NSApplication, open urls: [URL]) {
        var groups: [(folder: URL, first: URL)] = []
        for url in urls {
            let folder = Self.folder(of: url)
            if !groups.contains(where: { $0.folder == folder }) { groups.append((folder, url)) }
        }
        for group in groups {
            if let existing = controllers.first(where: { $0.directory?.normalizedFileURL == group.folder }) {
                existing.show(group.first)
                existing.showWindow(nil)
                continue
            }
            let controller = controllers.first(where: \.isEmpty) ?? makeViewer()
            // 先显示窗口，让画布有真实大小，第一次解码就按窗口尺寸来，不会先糊后清。
            controller.showWindow(nil)
            controller.open(group.first)
        }
    }

    /// 文件夹本身，或图片所在的文件夹（已规范化，用于比较）。
    private static func folder(of url: URL) -> URL {
        var isDirectory: ObjCBool = false
        FileManager.default.fileExists(atPath: url.path, isDirectory: &isDirectory)
        return (isDirectory.boolValue ? url : url.deletingLastPathComponent()).normalizedFileURL
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    @objc func showAbout(_ sender: Any?) {
        AboutPanel.show()
    }

    @objc func openDocument(_ sender: Any?) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = false
        panel.allowedContentTypes = SupportedTypes.contentTypes
        panel.begin { [weak self] response in
            guard response == .OK, let url = panel.url else { return }
            self?.application(NSApp, open: [url])
        }
    }

    private func makeViewer() -> ViewerWindowController {
        let controller = ViewerWindowController()
        controller.onClose = { [weak self, weak controller] in
            self?.controllers.removeAll { $0 === controller }
        }
        controllers.append(controller)
        return controller
    }
}
