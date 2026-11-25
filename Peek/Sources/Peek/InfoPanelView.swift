import AppKit
import PeekCore

/// 右侧的信息面板：文件名、尺寸、大小和常用 EXIF。
final class InfoPanelView: NSView {
    static let width: CGFloat = 240
    private let grid = NSGridView()

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.backgroundColor = NSColor(white: 0.09, alpha: 1).cgColor
        grid.rowSpacing = 8
        grid.columnSpacing = 10
        grid.translatesAutoresizingMaskIntoConstraints = false
        addSubview(grid)
        translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            widthAnchor.constraint(equalToConstant: Self.width),
            grid.topAnchor.constraint(equalTo: topAnchor, constant: 16),
            grid.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 14),
            grid.trailingAnchor.constraint(lessThanOrEqualTo: trailingAnchor, constant: -14),
        ])
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    func show(_ rows: [InfoRow]) {
        while grid.numberOfRows > 0 { grid.removeRow(at: 0) }
        for row in rows {
            let label = NSTextField(labelWithString: row.label)
            label.textColor = .secondaryLabelColor
            label.font = .systemFont(ofSize: 12)
            let value = NSTextField(wrappingLabelWithString: row.value)
            value.textColor = .labelColor
            value.font = .systemFont(ofSize: 12)
            // 不可选中，否则点一下就把键盘焦点从画布抢走，单键快捷键失效。
            value.isSelectable = false
            value.preferredMaxLayoutWidth = Self.width - 90
            grid.addRow(with: [label, value])
        }
        if grid.numberOfColumns > 0 {
            grid.column(at: 0).xPlacement = .trailing
        }
    }
}
