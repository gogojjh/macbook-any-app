// 生成 AiEar 的应用图标：靛蓝到紫色的圆角方块上，一只白色的耳朵听着左边传来的声波，右上角一颗小星表示 AI。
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
    let gradient = NSGradient(
        starting: NSColor(calibratedRed: 0.24, green: 0.27, blue: 0.80, alpha: 1),
        ending: NSColor(calibratedRed: 0.45, green: 0.20, blue: 0.70, alpha: 1)
    )!
    gradient.draw(in: NSBezierPath(roundedRect: body, xRadius: body.width * 0.225, yRadius: body.width * 0.225), angle: -60)

    // 以 body 为单位正方形取点，(0, 0) 在左下角。
    func p(_ x: CGFloat, _ y: CGFloat) -> NSPoint {
        NSPoint(x: body.minX + body.width * x, y: body.minY + body.height * y)
    }
    let stroke = body.width * 0.075

    // 耳廓：从耳屏前方往上绕过耳轮顶部，沿后缘下来，到耳垂收一个小弯。
    let ear = NSBezierPath()
    ear.move(to: p(0.42, 0.52))
    ear.curve(to: p(0.60, 0.80), controlPoint1: p(0.40, 0.70), controlPoint2: p(0.48, 0.80))
    ear.curve(to: p(0.80, 0.58), controlPoint1: p(0.73, 0.80), controlPoint2: p(0.80, 0.70))
    ear.curve(to: p(0.66, 0.36), controlPoint1: p(0.80, 0.46), controlPoint2: p(0.70, 0.42))
    ear.curve(to: p(0.56, 0.22), controlPoint1: p(0.61, 0.30), controlPoint2: p(0.62, 0.22))
    ear.curve(to: p(0.47, 0.28), controlPoint1: p(0.51, 0.22), controlPoint2: p(0.48, 0.24))
    // 耳甲：和耳轮平行的一道内弧，开口朝左下。
    let inner = p(0.61, 0.57)
    ear.move(to: NSPoint(x: inner.x + body.width * 0.085 * cos(.pi * 200 / 180), y: inner.y + body.width * 0.085 * sin(.pi * 200 / 180)))
    ear.appendArc(withCenter: inner, radius: body.width * 0.085, startAngle: 200, endAngle: -40, clockwise: true)
    ear.lineWidth = stroke
    ear.lineCapStyle = .round
    ear.lineJoinStyle = .round
    NSColor.white.setStroke()
    ear.stroke()

    // 声波：以耳朵为圆心、在左边展开的三道弧，越远越淡。
    let center = p(0.62, 0.52)
    for (index, radius) in [0.29, 0.39, 0.49].enumerated() {
        let wave = NSBezierPath()
        wave.appendArc(withCenter: center, radius: body.width * radius, startAngle: 150, endAngle: 210)
        wave.lineWidth = stroke * 0.7
        wave.lineCapStyle = .round
        NSColor(calibratedRed: 0.45, green: 0.90, blue: 1, alpha: 1 - CGFloat(index) * 0.28).setStroke()
        wave.stroke()
    }

    // 右上角的四角星。
    let star = NSBezierPath()
    let c = p(0.82, 0.82)
    let r = body.width * 0.08
    let w = r * 0.28
    star.move(to: NSPoint(x: c.x, y: c.y + r))
    star.curve(to: NSPoint(x: c.x + r, y: c.y), controlPoint1: NSPoint(x: c.x + w, y: c.y + w), controlPoint2: NSPoint(x: c.x + w, y: c.y + w))
    star.curve(to: NSPoint(x: c.x, y: c.y - r), controlPoint1: NSPoint(x: c.x + w, y: c.y - w), controlPoint2: NSPoint(x: c.x + w, y: c.y - w))
    star.curve(to: NSPoint(x: c.x - r, y: c.y), controlPoint1: NSPoint(x: c.x - w, y: c.y - w), controlPoint2: NSPoint(x: c.x - w, y: c.y - w))
    star.curve(to: NSPoint(x: c.x, y: c.y + r), controlPoint1: NSPoint(x: c.x - w, y: c.y + w), controlPoint2: NSPoint(x: c.x - w, y: c.y + w))
    NSColor(calibratedRed: 1, green: 0.85, blue: 0.40, alpha: 1).setFill()
    star.fill()

    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])!
}

for base in [16, 32, 128, 256, 512] {
    try drawIcon(pixels: base).write(to: output.appendingPathComponent("icon_\(base)x\(base).png"))
    try drawIcon(pixels: base * 2).write(to: output.appendingPathComponent("icon_\(base)x\(base)@2x.png"))
}
