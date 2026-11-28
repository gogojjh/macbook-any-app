import AppKit

// 程序入口在主线程运行。
MainActor.assumeIsolated {
    let app = NSApplication.shared
    let controller = AppController()
    app.delegate = controller
    // 只在菜单栏显示，没有程序坞图标。
    app.setActivationPolicy(.accessory)
    app.run()
}
