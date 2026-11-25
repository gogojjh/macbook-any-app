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

    func application(_ application: NSApplication, open urls: [URL]) {
        for url in urls {
            let controller = controllers.first(where: \.isEmpty) ?? makeViewer()
            controller.open(url)
            controller.showWindow(nil)
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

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
