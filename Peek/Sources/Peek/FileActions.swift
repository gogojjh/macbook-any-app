import AppKit
import PeekCore
import UniformTypeIdentifiers

/// 和文件打交道的操作：废纸篓、访达、剪贴板、重命名对话框，以及错误提示文字。
enum FileActions {
    static func moveToTrash(_ url: URL) throws {
        try FileManager.default.trashItem(at: url, resultingItemURL: nil)
    }

    static func revealInFinder(_ url: URL) {
        NSWorkspace.shared.activateFileViewerSelecting([url])
    }

    /// 写入文件 URL 和原始文件数据。JPEG、PNG 之外的格式再附一份 TIFF，方便粘贴到不认识该格式的应用。
    static func copyToPasteboard(_ url: URL, displayed: CGImage?) {
        let pasteboard = NSPasteboard.general
        pasteboard.clearContents()
        let item = NSPasteboardItem()
        item.setString(url.absoluteString, forType: .fileURL)
        // 视频只拷贝文件本身，不把整段视频读进剪贴板。
        if !SupportedTypes.isVideo(url), let type = UTType(filenameExtension: url.pathExtension), let data = try? Data(contentsOf: url) {
            item.setData(data, forType: NSPasteboard.PasteboardType(type.identifier))
            if type != .jpeg, type != .png, let image = displayed {
                let rep = NSBitmapImageRep(cgImage: image)
                if let tiff = rep.tiffRepresentation { item.setData(tiff, forType: .tiff) }
            }
        }
        pasteboard.writeObjects([item])
    }

    /// 弹出重命名表单。文本框预先选中不含扩展名的部分。
    static func askForNewName(current url: URL, in window: NSWindow, completion: @escaping (String) -> Void) {
        let alert = NSAlert()
        alert.messageText = "重命名"
        alert.informativeText = "输入新的文件名。不写扩展名时保留原来的扩展名。"
        alert.addButton(withTitle: "重命名")
        alert.addButton(withTitle: "取消")
        let field = NSTextField(string: url.lastPathComponent)
        field.frame = NSRect(x: 0, y: 0, width: 280, height: 24)
        alert.accessoryView = field
        alert.window.initialFirstResponder = field
        alert.beginSheetModal(for: window) { response in
            guard response == .alertFirstButtonReturn else { return }
            completion(field.stringValue)
        }
        let baseLength = (url.deletingPathExtension().lastPathComponent as NSString).length
        DispatchQueue.main.async {
            field.currentEditor()?.selectedRange = NSRange(location: 0, length: baseLength)
        }
    }

    static func message(for error: Error) -> String {
        switch error {
        case ImageFolderError.invalidName: return "文件名无效"
        case ImageFolderError.nameAlreadyExists: return "已有同名文件"
        case ImageFolderError.noImages: return "这里没有可以打开的图片"
        case ImageSaveError.unsupportedFormat: return "这种格式不支持保存旋转和翻转"
        case ImageSaveError.unreadable: return "图片无法读取"
        case ImageSaveError.writeFailed: return "无法写入，可能没有权限"
        default:
            let code = (error as NSError).code
            if code == NSFileWriteNoPermissionError || code == NSFileReadNoPermissionError { return "没有权限" }
            return "操作失败：\(error.localizedDescription)"
        }
    }
}
