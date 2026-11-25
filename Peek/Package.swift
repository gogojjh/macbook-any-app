// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "Peek",
    platforms: [.macOS(.v14)],
    targets: [
        .target(name: "PeekCore"),
        .testTarget(name: "PeekCoreTests", dependencies: ["PeekCore"]),
    ]
)
