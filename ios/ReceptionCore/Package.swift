// swift-tools-version: 6.0
// ReceptionCore: the iPhone app's logic as a Swift package (plan section 1).
// Model and Recorder build and test on Linux; Apple-only code sits behind
// `#if canImport(...) && os(iOS)`. Later targets (Privacy, NetTest, Upload) follow the
// same naming: ReceptionPrivacy, ReceptionNetTest, ReceptionUpload.
import PackageDescription

let package = Package(
    name: "ReceptionCore",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [
        .library(name: "ReceptionModel", targets: ["ReceptionModel"]),
        .library(name: "ReceptionRecorder", targets: ["ReceptionRecorder"]),
        .library(name: "ReceptionFakes", targets: ["ReceptionFakes"]),
        .library(name: "ReceptionNetTest", targets: ["ReceptionNetTest"]),
    ],
    targets: [
        .target(name: "ReceptionModel"),
        .target(name: "ReceptionRecorder", dependencies: ["ReceptionModel"]),
        .target(name: "ReceptionFakes", dependencies: ["ReceptionModel", "ReceptionRecorder"]),
        .target(name: "ReceptionNetTest", dependencies: ["ReceptionModel", "ReceptionRecorder"]),
        .testTarget(name: "ReceptionModelTests", dependencies: ["ReceptionModel"]),
        .testTarget(
            name: "ReceptionRecorderTests",
            dependencies: ["ReceptionModel", "ReceptionRecorder", "ReceptionFakes"]
        ),
        .testTarget(
            name: "ReceptionNetTestTests",
            dependencies: ["ReceptionModel", "ReceptionRecorder", "ReceptionFakes", "ReceptionNetTest"]
        ),
    ]
)
