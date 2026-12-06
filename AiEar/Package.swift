// swift-tools-version: 6.0
import Foundation
import PackageDescription

// scripts/fetch-deps.sh 把 sherpa-onnx 的动态库放在 Vendor/lib，头文件放在 Vendor/include。
let vendorLib = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Vendor/lib").path

let package = Package(
    name: "AiEar",
    platforms: [.macOS(.v14)],
    targets: [
        .systemLibrary(name: "CSherpaOnnx", path: "Sources/CSherpaOnnx"),
        .target(name: "AiEarCore"),
        // 用 C++ 接住 sherpa-onnx 识别时抛出的异常，避免程序退出。
        .target(
            name: "CSherpaSafe",
            linkerSettings: [.unsafeFlags(["-L", vendorLib]), .linkedLibrary("sherpa-onnx-c-api")]
        ),
        .target(
            name: "AiEarEngine",
            dependencies: ["CSherpaOnnx", "CSherpaSafe", "AiEarCore"],
            swiftSettings: [.swiftLanguageMode(.v5)],
            // 编译和测试时从 Vendor/lib 找动态库。打包时 build-app.sh 去掉这条路径，改从 App 包内加载。
            linkerSettings: [.unsafeFlags(["-L", vendorLib, "-Xlinker", "-rpath", "-Xlinker", vendorLib])]
        ),
        .executableTarget(
            name: "AiEar",
            dependencies: ["AiEarCore", "AiEarEngine"],
            swiftSettings: [.swiftLanguageMode(.v5)],
            linkerSettings: [.unsafeFlags(["-Xlinker", "-rpath", "-Xlinker", "@executable_path/../Frameworks"])]
        ),
        .testTarget(name: "AiEarCoreTests", dependencies: ["AiEarCore"]),
        .testTarget(
            name: "AiEarEngineTests",
            dependencies: ["AiEarEngine", "AiEarCore", "CSherpaOnnx"],
            swiftSettings: [.swiftLanguageMode(.v5)]
        ),
    ]
)
