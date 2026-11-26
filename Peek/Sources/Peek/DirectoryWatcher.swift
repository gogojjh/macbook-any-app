import Foundation

/// 监视一个文件夹，里面的文件增删或改名后，停顿 0.3 秒再回调一次（在主线程）。
final class DirectoryWatcher {
    let directory: URL
    private let source: DispatchSourceFileSystemObject
    private var pending: DispatchWorkItem?

    init?(_ directory: URL, onChange: @escaping () -> Void) {
        let descriptor = Darwin.open(directory.path, O_EVTONLY)
        guard descriptor >= 0 else { return nil }
        self.directory = directory
        source = DispatchSource.makeFileSystemObjectSource(
            fileDescriptor: descriptor, eventMask: [.write, .rename, .delete], queue: .main
        )
        source.setEventHandler { [weak self] in
            guard let self else { return }
            self.pending?.cancel()
            let work = DispatchWorkItem(block: onChange)
            self.pending = work
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3, execute: work)
        }
        source.setCancelHandler { close(descriptor) }
        source.resume()
    }

    deinit {
        pending?.cancel()
        source.cancel()
    }
}
