// 生成 Peek 的应用图标：深灰圆角方块上一个白色取景框和一座小山。
// 用法：swift scripts/make-icon.swift <输出的 .iconset 目录>
import AppKit

let output = URL(fileURLWithPath: CommandLine.arguments[1])
try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)

func drawIcon(pixels: Int) -> Data {
    let size = CGFloat(pixels)
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels, bitsPerSample: 8,
        samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
        bytesPerRow: 0, bitsPerPixel: 0
    )!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)

    // macOS 图标的标准留白：内容占画布约 80%。
    let inset = size * 0.1
    let body = NSRect(x: inset, y: inset, width: size - 2 * inset, height: size - 2 * inset)
    let gradient = NSGradient(starting: NSColor(white: 0.30, alpha: 1), ending: NSColor(white: 0.12, alpha: 1))!
    gradient.draw(in: NSBezierPath(roundedRect: body, xRadius: body.width * 0.225, yRadius: body.width * 0.225), angle: -90)

    let frame = body.insetBy(dx: body.width * 0.2, dy: body.height * 0.26)
    let framePath = NSBezierPath(roundedRect: frame, xRadius: frame.width * 0.06, yRadius: frame.width * 0.06)
    framePath.lineWidth = max(1, size * 0.03)
    NSColor.white.setStroke()
    framePath.stroke()

    let mountain = NSBezierPath()
    mountain.move(to: NSPoint(x: frame.minX + frame.width * 0.08, y: frame.minY + frame.height * 0.12))
    mountain.line(to: NSPoint(x: frame.minX + frame.width * 0.40, y: frame.minY + frame.height * 0.62))
    mountain.line(to: NSPoint(x: frame.minX + frame.width * 0.60, y: frame.minY + frame.height * 0.32))
    mountain.line(to: NSPoint(x: frame.minX + frame.width * 0.72, y: frame.minY + frame.height * 0.46))
    mountain.line(to: NSPoint(x: frame.minX + frame.width * 0.92, y: frame.minY + frame.height * 0.12))
    mountain.close()
    NSColor(calibratedRed: 0.36, green: 0.68, blue: 1, alpha: 1).setFill()
    mountain.fill()

    let sun = frame.width * 0.13
    NSColor(calibratedRed: 1, green: 0.8, blue: 0.3, alpha: 1).setFill()
    NSBezierPath(ovalIn: NSRect(
        x: frame.minX + frame.width * 0.68, y: frame.minY + frame.height * 0.62, width: sun, height: sun
    )).fill()

    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])!
}

for base in [16, 32, 128, 256, 512] {
    try drawIcon(pixels: base).write(to: output.appendingPathComponent("icon_\(base)x\(base).png"))
    try drawIcon(pixels: base * 2).write(to: output.appendingPathComponent("icon_\(base)x\(base)@2x.png"))
}
