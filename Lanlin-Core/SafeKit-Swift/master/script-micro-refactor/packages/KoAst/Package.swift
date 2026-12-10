// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "KoAst",
    platforms: [.macOS(.v13)],
    products: [
        .executable(name: "ko-ast", targets: ["KoAst"]),
    ],
    dependencies: [
        .package(url: "https://github.com/swiftlang/swift-syntax.git", from: "600.0.0"),
    ],
    targets: [
        .executableTarget(
            name: "KoAst",
            dependencies: [
                .product(name: "SwiftSyntax", package: "swift-syntax"),
                .product(name: "SwiftParser", package: "swift-syntax"),
                .product(name: "SwiftBasicFormat", package: "swift-syntax"),
            ],
            path: "Sources/KoAst",
            resources: [
                .process("Resources/skip_rules.json"),
                .process("Resources/default_paths.json"),
                .process("Resources/ko_ast_config.json"),
                .copy("Resources/param_use_templates"),
                .copy("Resources/closure_extra_templates"),
            ]
        ),
        .testTarget(
            name: "KoAstTests",
            dependencies: [
                "KoAst",
                .product(name: "SwiftSyntax", package: "swift-syntax"),
                .product(name: "SwiftParser", package: "swift-syntax"),
            ],
            path: "Tests/KoAstTests"
        ),
    ]
)
