import XCTest
@testable import KoAst

final class RegroupHolderShortcutTests: XCTestCase {
    func testRoutingSyncPreservesHostContainerHolderShortcut() {
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_webTeardown": KoRegroupMethodRoute(
                methodName: "ko_webTeardown",
                className: "KoR152_2",
                accessPath: "KoKernel.ko_shared.ko_c15_11.ko_152_2",
                form: .instance,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
        ]
        let source = """
        final class KoRC15_11 {
            var ko_152_2: KoR152_2!

            func ko_webTeardown(uuid typeName: Bool, context vc: UIViewController, stage attribute: UInt, width enumType: Int) {
                ko_152_2.ko_webTeardown(uuid: typeName, context: vc, stage: attribute, width: enumType)
            }
        }
        """
        let synced = KoRegroupRoutingCallSync.sync(
            source: source,
            fileName: "KoRC15_11.swift",
            routing: routing
        )
        XCTAssertTrue(synced.contains("ko_152_2.ko_webTeardown("), synced)
        XCTAssertFalse(synced.contains("KoKernel.ko_shared.ko_c15_11.ko_152_2.ko_webTeardown("), synced)
    }

    func testRoutingSyncStillRewritesBareRoutedCall() {
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_webTeardown": KoRegroupMethodRoute(
                methodName: "ko_webTeardown",
                className: "KoR152_2",
                accessPath: "KoKernel.ko_shared.ko_c15_11.ko_152_2",
                form: .instance,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
        ]
        let source = """
        struct KoR53E_12 {
            func ko_forward() {
                ko_webTeardown(uuid: false, context: vc, stage: 0, width: 0)
            }
        }
        """
        let synced = KoRegroupRoutingCallSync.sync(
            source: source,
            fileName: "KoR53E_12.swift",
            routing: routing
        )
        XCTAssertTrue(
            synced.contains("KoKernel.ko_shared.ko_c15_11.ko_152_2.ko_webTeardown("),
            synced
        )
    }

    func testLayoutReaderDetectsComputedHolderProperty() throws {
        let kernel = """
        @objcMembers class KoKernel: NSObject {
            static let ko_shared = KoKernel()
        }
        """
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        try kernel.write(to: dir.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
        try """
        struct KoRAE3_0 {
            private static var _ko_473_1_storage: KoR473_1?
            var ko_473_1: KoR473_1 {
                if let cached = Self._ko_473_1_storage { return cached }
                let created = KoR473_1(shortValue: KoKernel.ko_shared)
                Self._ko_473_1_storage = created
                return created
            }
            static let ko_live = KoRAE3_0()
        }
        final class KoR473_1 {
            var ko_host: KoKernel
            init(shortValue: KoKernel) { self.ko_host = shortValue }
            func ko_webScriptOpenInternalWeb(_ body: Any) {}
        }
        """.write(to: dir.appendingPathComponent("KoRAE3_0.swift"), atomically: true, encoding: .utf8)

        let classes = KoRegroupExistingLayoutReader.readWrapClasses(directory: dir, kernelSource: kernel)
        let nested = try XCTUnwrap(classes.first { $0.className == "KoR473_1" })
        XCTAssertEqual(nested.koKernelHolderName, "ko_473_1")
        XCTAssertEqual(nested.hostContainer?.className, "KoRAE3_0")
        let routing = KoRegroupWrapPlanner.buildRouting(from: classes)
        XCTAssertEqual(routing["ko_webScriptOpenInternalWeb"]?.accessPath, "KoRAE3_0.ko_live.ko_473_1")
    }

    func testWrapRoutingSyncPreservesComputedHolderShortcut() {
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_webScriptOpenInternalWeb": KoRegroupMethodRoute(
                methodName: "ko_webScriptOpenInternalWeb",
                className: "KoR473_1",
                accessPath: "KoRAE3_0.ko_live.ko_473_1",
                form: .instance,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
        ]
        let source = """
        struct KoRAE3_0 {
            func ko_webScriptOpenInternalWeb(_ body: Any) {
                ko_473_1.ko_webScriptOpenInternalWeb(body)
            }
        }
        """
        let synced = KoRegroupWrapCallSync.syncWithRoutingCatalog(
            source: source,
            fileName: "KoRAE3_0.swift",
            redirects: [:],
            wrapRouting: [:],
            routingCatalog: routing
        )
        XCTAssertTrue(synced.contains("ko_473_1.ko_webScriptOpenInternalWeb("), synced)
        XCTAssertFalse(synced.contains("KoR473_1.ko_webScriptOpenInternalWeb("), synced)
    }

    func testWrapRoutingSyncDoesNotRewriteLocalHolderWhenAccessPathIsBareClassName() {
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_webScriptOpenInternalWeb": KoRegroupMethodRoute(
                methodName: "ko_webScriptOpenInternalWeb",
                className: "KoR473_1",
                accessPath: "KoR473_1",
                form: .instance,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
        ]
        let source = """
        struct KoRAE3_0 {
            func ko_webScriptOpenInternalWeb(_ body: Any) {
                ko_473_1.ko_webScriptOpenInternalWeb(body)
            }
        }
        """
        let synced = KoRegroupWrapCallSync.syncWithRoutingCatalog(
            source: source,
            fileName: "KoRAE3_0.swift",
            redirects: [:],
            wrapRouting: [:],
            routingCatalog: routing
        )
        XCTAssertTrue(synced.contains("ko_473_1.ko_webScriptOpenInternalWeb("), synced)
        XCTAssertFalse(synced.contains("KoR473_1.ko_webScriptOpenInternalWeb("), synced)
    }
}
