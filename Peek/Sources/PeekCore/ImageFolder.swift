import Foundation

public enum ImageFolderError: Error, Equatable {
    /// 目录里没有可显示的图片。
    case noImages
    /// 新文件名为空、含有 "/" 或 ":"，或以 "." 开头。
    case invalidName
    /// 目录里已经有同名文件（不区分大小写）。
    case nameAlreadyExists
}

/// 一个文件夹里的图片列表，以及当前看到第几张。
/// 排序与访达一致（localizedStandardCompare），只收录受支持格式的普通文件。
public struct ImageFolder: Sendable {
    public let directory: URL
    public private(set) var files: [URL]
    public private(set) var currentIndex: Int

    /// 传入文件夹时从第一张开始；传入图片文件时定位到该文件。
    public init(opening url: URL) throws {
        var isDirectory: ObjCBool = false
        FileManager.default.fileExists(atPath: url.path, isDirectory: &isDirectory)
        let directory = isDirectory.boolValue ? url : url.deletingLastPathComponent()
        let files = ImageFolder.scan(directory)
        guard !files.isEmpty else { throw ImageFolderError.noImages }
        self.directory = directory
        self.files = files
        if isDirectory.boolValue {
            currentIndex = 0
        } else {
            let name = url.lastPathComponent
            currentIndex = files.firstIndex { $0.lastPathComponent == name } ?? 0
        }
    }

    public var count: Int { files.count }
    public var isEmpty: Bool { files.isEmpty }
    public var current: URL? { files.indices.contains(currentIndex) ? files[currentIndex] : nil }

    /// 窗口标题，例如 "IMG_0001.jpg（3 / 120）"。
    public var titleText: String {
        guard let current else { return "Peek" }
        return "\(current.lastPathComponent)（\(currentIndex + 1) / \(count)）"
    }

    /// 当前图片前后各一张，用于预加载。
    public var neighbors: [URL] {
        [currentIndex - 1, currentIndex + 1].compactMap { files.indices.contains($0) ? files[$0] : nil }
    }

    @discardableResult
    public mutating func next() -> Bool {
        guard currentIndex + 1 < count else { return false }
        currentIndex += 1
        return true
    }

    @discardableResult
    public mutating func previous() -> Bool {
        guard currentIndex > 0 else { return false }
        currentIndex -= 1
        return true
    }

    @discardableResult
    public mutating func select(_ index: Int) -> Bool {
        guard files.indices.contains(index) else { return false }
        currentIndex = index
        return true
    }

    /// 从列表中移除一项（例如已移到废纸篓）。当前项被移除时显示下一张，没有下一张就显示上一张。
    public mutating func remove(at index: Int) {
        guard files.indices.contains(index) else { return }
        files.remove(at: index)
        if index < currentIndex || currentIndex >= files.count {
            currentIndex = max(currentIndex - 1, 0)
        }
    }

    /// 在磁盘上重命名第 index 张图片，返回新的 URL。
    /// 新名字没有受支持的扩展名时，自动沿用原扩展名。
    public mutating func rename(at index: Int, to newName: String) throws -> URL {
        guard files.indices.contains(index) else { throw ImageFolderError.invalidName }
        let trimmed = newName.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !trimmed.contains("/"), !trimmed.contains(":"), !trimmed.hasPrefix(".") else {
            throw ImageFolderError.invalidName
        }
        let old = files[index]
        var name = trimmed
        if !SupportedTypes.extensions.contains((name as NSString).pathExtension.lowercased()) {
            name += "." + old.pathExtension
        }
        if name == old.lastPathComponent { return old }

        let target = directory.appendingPathComponent(name)
        let clashes = files.contains { $0 != old && $0.lastPathComponent.lowercased() == name.lowercased() }
        let caseOnlyChange = name.lowercased() == old.lastPathComponent.lowercased()
        if clashes || (!caseOnlyChange && FileManager.default.fileExists(atPath: target.path)) {
            throw ImageFolderError.nameAlreadyExists
        }
        try FileManager.default.moveItem(at: old, to: target)

        let currentName = index == currentIndex ? name : current?.lastPathComponent
        files[index] = target
        files.sort { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }
        if let currentName, let newIndex = files.firstIndex(where: { $0.lastPathComponent == currentName }) {
            currentIndex = newIndex
        }
        return target
    }

    /// 重新扫描目录。当前文件还在就继续指向它，否则停在最近的位置。
    public mutating func refresh() {
        let currentName = current?.lastPathComponent
        files = ImageFolder.scan(directory)
        if let currentName, let index = files.firstIndex(where: { $0.lastPathComponent == currentName }) {
            currentIndex = index
        } else {
            currentIndex = min(currentIndex, max(files.count - 1, 0))
        }
    }

    static func scan(_ directory: URL) -> [URL] {
        let keys: [URLResourceKey] = [.isRegularFileKey]
        let contents = (try? FileManager.default.contentsOfDirectory(
            at: directory, includingPropertiesForKeys: keys, options: [.skipsHiddenFiles]
        )) ?? []
        return contents
            .filter { SupportedTypes.isSupported($0) }
            .filter { (try? $0.resourceValues(forKeys: Set(keys)).isRegularFile) == true }
            .sorted { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }
    }
}
