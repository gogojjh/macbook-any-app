// swift-tools-version: 6.0
import Foundation
import PackageDescription

// scripts/fetch-deps.sh 把 sherpa-onnx 的动态库放在 Vendor/lib，头文件放在 Vendor/include。
let vendorLib = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Vendor/lib").path

let package = Package(
    name: "Dictate",
    platforms: [.macOS(.v14)],
    targets: [
        .systemLibrary(name: "CSherpaOnnx", path: "Sources/CSherpaOnnx"),
        .target(name: "DictateCore"),
        .target(
            name: "DictateEngine",
            dependencies: ["CSherpaOnnx"],
            swiftSettings: [.swiftLanguageMode(.v5)],
            // 编译和测试时从 Vendor/lib 找动态库。打包时 build-app.sh 去掉这条路径，改从 App 包内加载。
            linkerSettings: [.unsafeFlags(["-L", vendorLib, "-Xlinker", "-rpath", "-Xlinker", vendorLib])]
        ),
        .executableTarget(
            name: "Dictate",
            dependencies: ["DictateCore", "DictateEngine"],
            swiftSettings: [.swiftLanguageMode(.v5)],
            linkerSettings: [.unsafeFlags(["-Xlinker", "-rpath", "-Xlinker", "@executable_path/../Frameworks"])]
        ),
        .testTarget(name: "DictateCoreTests", dependencies: ["DictateCore"]),
        .testTarget(
            name: "DictateEngineTests",
            dependencies: ["DictateEngine", "DictateCore", "CSherpaOnnx"],
            swiftSettings: [.swiftLanguageMode(.v5)]
        ),
    ]
)
