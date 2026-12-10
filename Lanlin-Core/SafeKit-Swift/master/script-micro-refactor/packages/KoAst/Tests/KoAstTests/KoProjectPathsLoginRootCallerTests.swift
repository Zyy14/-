import XCTest
@testable import KoAst

final class KoProjectPathsLoginRootCallerTests: XCTestCase {
    private var tempRoot: URL!

    override func setUp() {
        super.setUp()
        tempRoot = FileManager.default.temporaryDirectory
            .appendingPathComponent("koast-loginroot-\(UUID().uuidString)", isDirectory: true)
        try? FileManager.default.createDirectory(at: tempRoot, withIntermediateDirectories: true)
        setenv("KO_AST_PROJECT_ROOT", tempRoot.path, 1)
    }

    override func tearDown() {
        unsetenv("KO_AST_PROJECT_ROOT")
        try? FileManager.default.removeItem(at: tempRoot)
        tempRoot = nil
        super.tearDown()
    }

    private func writeCoreStub() throws {
        let core = tempRoot.appendingPathComponent("Runner/src/Core", isDirectory: true)
        try FileManager.default.createDirectory(at: core, withIntermediateDirectories: true)
        try """
        import UIKit
        class KoKernel {
            static let ko_shared = KoKernel()
            func ko_loginRootViewController() -> UIViewController { UIViewController() }
        }
        """.write(to: core.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
    }

    func testDiscoversKoKernelSharedLoginRootOutsideCore() throws {
        try writeCoreStub()
        let entry = tempRoot.appendingPathComponent("Runner/AppEntry.swift")
        try """
        import UIKit
        @main
        class Boot: UIResponder, UIApplicationDelegate {
            var window: UIWindow?
            func applicationDidFinishLaunching(_ application: UIApplication) {
                window?.rootViewController = KoKernel.ko_shared.ko_loginRootViewController()
            }
        }
        """.write(to: entry, atomically: true, encoding: .utf8)

        let found = KoProjectPaths.discoverExternalLoginRootCallerURLs()
        XCTAssertEqual(found.map(\.lastPathComponent), ["AppEntry.swift"], "\(found)")
        let defaults = KoProjectPaths.defaultSourceURLs()
        XCTAssertTrue(defaults.contains(where: { $0.lastPathComponent == "AppEntry.swift" }), "\(defaults)")
        XCTAssertFalse(defaults.contains(where: { $0.lastPathComponent == "AppDelegate.swift" }))
    }

    func testDiscoversClassicAppDelegateCallSite() throws {
        try writeCoreStub()
        let appDelegate = tempRoot.appendingPathComponent("Runner/AppDelegate.swift")
        try """
        import Flutter
        @main
        class AppDelegate: FlutterAppDelegate {
            override func application(
                _ application: UIApplication,
                didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
            ) -> Bool {
                window?.rootViewController = KoKernel.ko_shared.ko_loginRootViewController()
                return true
            }
        }
        """.write(to: appDelegate, atomically: true, encoding: .utf8)

        let found = KoProjectPaths.discoverExternalLoginRootCallerURLs()
        XCTAssertTrue(found.contains(where: { $0.lastPathComponent == "AppDelegate.swift" }), "\(found)")
    }

    func testIgnoresCoreMethodDefinition() throws {
        try writeCoreStub()
        let found = KoProjectPaths.discoverExternalLoginRootCallerURLs()
        XCTAssertTrue(found.isEmpty, "\(found)")
    }

    func testDiscoversPostRegroupCallShapeOutsideCore() throws {
        try writeCoreStub()
        let entry = tempRoot.appendingPathComponent("Runner/SceneHost.swift")
        try """
        import UIKit
        enum SceneHost {
            static func attach() {
                UIApplication.shared.windows.first?.rootViewController =
                    (KoR65F_0.ko_loginRootViewController().0)
            }
        }
        """.write(to: entry, atomically: true, encoding: .utf8)

        let found = KoProjectPaths.discoverExternalLoginRootCallerURLs()
        XCTAssertTrue(found.contains(where: { $0.lastPathComponent == "SceneHost.swift" }), "\(found)")
    }

    /// -p 直接指向原生工程根（无 Runner/），例如 Keeper/src/Core + Keeper/AppDelegate.swift
    func testDiscoversKeeperStyleLayoutWithoutRunner() throws {
        let core = tempRoot.appendingPathComponent("src/Core", isDirectory: true)
        try FileManager.default.createDirectory(at: core, withIntermediateDirectories: true)
        try """
        import UIKit
        class KoKernel {
            static let ko_shared = KoKernel()
            func ko_loginRootViewController() -> UIViewController { UIViewController() }
        }
        """.write(to: core.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
        let entry = tempRoot.appendingPathComponent("AppDelegate.swift")
        try """
        import UIKit
        @main
        class AppDelegate: UIResponder, UIApplicationDelegate {
            var window: UIWindow?
            func applicationDidFinishLaunching(_ application: UIApplication) {
                window?.rootViewController = KoKernel.ko_shared.ko_loginRootViewController()
            }
        }
        """.write(to: entry, atomically: true, encoding: .utf8)

        XCTAssertTrue(
            KoProjectPaths.coreOutputDirectory().path.hasSuffix("/src/Core"),
            KoProjectPaths.coreOutputDirectory().path
        )
        XCTAssertTrue(
            KoProjectPaths.runnerSourceRoot().path.hasSuffix("/src"),
            KoProjectPaths.runnerSourceRoot().path
        )
        let found = KoProjectPaths.discoverExternalLoginRootCallerURLs()
        XCTAssertTrue(found.contains(where: { $0.lastPathComponent == "AppDelegate.swift" }), "\(found)")
        XCTAssertFalse(KoProjectPaths.defaultSourceURLs().contains(where: { $0.path.contains("/Runner/") }))
    }
}
