import XCTest
@testable import KoAst

final class RegroupReturnWrapCarrierSyncTests: XCTestCase {
    func testAppendCarriersToTargetFileFromOrphanSource() throws {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("koret-sync-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)

        defer { try? FileManager.default.removeItem(at: dir) }

        let carrier = """
        struct KoRRet_F079 {
            var callback: (data: Data, keyData: Data)?

            init() {}

            init(callback: (data: Data, keyData: Data)?) {
                self.callback = callback
            }
        }
        """

        let orphan = """
        import Foundation

        \(carrier)
        """

        let target = """
        import Foundation

        final class KoR123 {
            func ko_test() -> KoRRet_F079 { fatalError() }
        }
        """

        try orphan.write(to: dir.appendingPathComponent("KoData.swift"), atomically: true, encoding: .utf8)
        try target.write(to: dir.appendingPathComponent("KoR123.swift"), atomically: true, encoding: .utf8)

        let index = try KoRegroupReturnWrapCarrierSync.buildCarrierIndex(directory: dir)
        let merged = KoRegroupReturnWrapCarrierSync.appendCarriers(
            to: target,
            names: ["KoRRet_F079"],
            index: index
        )

        XCTAssertTrue(merged.contains("struct KoRRet_F079"))
        XCTAssertEqual(merged.components(separatedBy: "struct KoRRet_F079").count - 1, 1)
        XCTAssertFalse(merged.contains("KoRRet_F068"))
    }

    func testAppendPlannedCarriersIntoMethodSourceFile() throws {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("koret-plan-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        let source = """
        import Foundation

        class KoData {
            func ko_test() -> KoRRet_F079 { fatalError() }
        }
        """

        let carrier = KoReturnWrapCarrierPlan(
            structName: "KoRRet_F079",
            payloadProperty: "callback",
            payloadType: "(data: Data, keyData: Data)?",
            extraProperties: []
        )
        let method = KoReturnWrapCollectedMethod(
            name: "ko_test",
            file: "KoData.swift",
            isStatic: false,
            hasObjcAttribute: false,
            isOverride: false,
            returnTypeText: "KoRRet_F079"
        )
        let plan = KoReturnWrapPlan(
            method: method,
            strategy: .carrier(carrier, wrapSeed: 1, access: KoReturnWrapAccess(suffix: ".callback"))
        )

        let updated = KoReturnWrapMethodRewriter.rewrite(
            source: source,
            plans: [plan],
            fileName: "KoData.swift",
            appendLocalCarriers: true
        ) ?? source

        XCTAssertTrue(updated.contains("struct KoRRet_F079"))
        XCTAssertTrue(updated.contains("func ko_test() -> KoRRet_F079"))
        XCTAssertEqual(updated.components(separatedBy: "struct KoRRet_F079").count - 1, 1)
    }

    func testAppendPlannedClassCarrierIntoMethodSourceFile() throws {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("koret-plan-class-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        let source = """
        import Foundation

        class KoData {
            func ko_classCarrier() -> KoRRet_C1A5 { fatalError() }
        }
        """

        let carrier = KoReturnWrapCarrierPlan(
            structName: "KoRRet_C1A5",
            payloadProperty: "payload",
            payloadType: "String",
            extraProperties: [],
            isClass: true
        )
        let method = KoReturnWrapCollectedMethod(
            name: "ko_classCarrier",
            file: "KoData.swift",
            isStatic: false,
            hasObjcAttribute: false,
            isOverride: false,
            returnTypeText: "KoRRet_C1A5"
        )
        let plan = KoReturnWrapPlan(
            method: method,
            strategy: .carrier(carrier, wrapSeed: 1, access: KoReturnWrapAccess(suffix: ".payload"))
        )

        let updated = KoReturnWrapMethodRewriter.rewrite(
            source: source,
            plans: [plan],
            fileName: "KoData.swift",
            appendLocalCarriers: true
        ) ?? source

        XCTAssertTrue(updated.contains("class KoRRet_C1A5"))
    }

    func testAppendCarriersSkipsExistingTypes() {
        let source = """
        import Foundation

        struct KoRRet_F079 {
            var callback: String
            init(callback: String) { self.callback = callback }
        }

        final class KoR123 {}
        """

        let index = [
            "KoRRet_F079": """
            struct KoRRet_F079 {
                var callback: Int
                init(callback: Int) { self.callback = callback }
            }
            """,
        ]

        let merged = KoRegroupReturnWrapCarrierSync.appendCarriers(
            to: source,
            names: ["KoRRet_F079"],
            index: index
        )

        XCTAssertEqual(merged, source)
    }

    func testRemoveSingleCarrierFromKernelTail() {
        let source = """
        extension UIViewController {
            @objc func ko_objc_kernelViewDidLoad() {
                ko_objc_kernelViewDidLoad()
            }
        }

        struct KoRRet_4A18 {
            var amount: UIViewController

            init(amount: UIViewController) {
                self.amount = amount
            }
        }
        """

        let pruned = KoRegroupReturnWrapCarrierSync.removeCarriers(
            from: source,
            names: ["KoRRet_4A18"]
        )

        XCTAssertFalse(pruned.contains("KoRRet_4A18"))
        XCTAssertFalse(pruned.contains("}}}"))
        XCTAssertTrue(pruned.trimmingCharacters(in: .whitespacesAndNewlines).hasSuffix("}"))
        XCTAssertTrue(pruned.contains("extension UIViewController"))
    }

    func testRemoveCarriersFromRegroupedKernelTail() {
        let source = """
        extension UIViewController {
            @objc func ko_objc_kernelViewDidLoad() {
                ko_objc_kernelViewDidLoad()
                        KoKernel.ko_shared.ko_ac9_18.ko_de9_2_1.ko_activateHost(self)
            }
        }

        struct KoRRet_7ADB {
            var total: UIViewController
            var transition: Double = 0

            init(total: UIViewController) {
                self.total = total
            }
        }

        struct KoRRet_DC0D {
            var variant: UIViewController
            var credential: Double = 0
            var limit: Int = 0

            init(variant: UIViewController) {
                self.variant = variant
            }
        }
        """

        let pruned = KoRegroupReturnWrapCarrierSync.removeCarriers(
            from: source,
            names: ["KoRRet_7ADB", "KoRRet_DC0D"]
        )

        XCTAssertFalse(pruned.contains("KoRRet_7ADB"))
        XCTAssertFalse(pruned.contains("KoRRet_DC0D"))
        XCTAssertFalse(pruned.contains("}}}"))
        XCTAssertTrue(pruned.contains("extension UIViewController"))
        XCTAssertTrue(pruned.hasSuffix("}\n") || pruned.hasSuffix("}\n\n"))
    }

    func testPruneOrphanCarriersRemovesStaleDefinitionsFromKernel() throws {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("koret-prune-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        let kernel = """
        import Foundation

        @objcMembers class KoKernel: NSObject {
            static let ko_shared = KoKernel()
        }

        struct KoRRet_F079 {
            var callback: String
            init(callback: String) { self.callback = callback }
        }
        """

        let target = """
        import Foundation

        final class KoR123 {
            func ko_test() -> KoRRet_F079 { fatalError() }
        }

        struct KoRRet_F079 {
            var callback: String
            init(callback: String) { self.callback = callback }
        }
        """

        try kernel.write(to: dir.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
        try target.write(to: dir.appendingPathComponent("KoR123.swift"), atomically: true, encoding: .utf8)

        try KoRegroupReturnWrapCarrierSync.pruneOrphanCarriers(in: dir)

        let prunedKernel = try String(contentsOf: dir.appendingPathComponent("KoKernel.swift"), encoding: .utf8)
        let keptTarget = try String(contentsOf: dir.appendingPathComponent("KoR123.swift"), encoding: .utf8)

        XCTAssertFalse(prunedKernel.contains("KoRRet_F079"))
        XCTAssertTrue(keptTarget.contains("KoRRet_F079"))
    }

    func testImportSyncAddsAdjustForADJConfigCarrier() {
        let source = """
        import Foundation
        struct KoRRet_ABCD {
            var action: ADJConfig?
        }
        """
        let synced = KoRegroupImportSync.sync(source: source)
        XCTAssertTrue(synced.contains("import Adjust"))
    }

    func testAppendCarriersSkipsGloballyPlacedNames() {
        let source = """
        import Foundation

        final class KoR123 {
            func ko_test() -> KoRRet_F079 { fatalError() }
        }
        """

        let index = [
            "KoRRet_F079": """
            struct KoRRet_F079 {
                var callback: String
                init(callback: String) { self.callback = callback }
            }
            """,
        ]

        let merged = KoRegroupReturnWrapCarrierSync.appendCarriers(
            to: source,
            names: ["KoRRet_F079"],
            index: index,
            alreadyPlacedGlobally: ["KoRRet_F079"]
        )

        XCTAssertEqual(merged, source)
    }

    func testPruneDuplicateCrossFileCarriersKeepsSingleDefinition() throws {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("koret-dedupe-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        let carrier = """
        class KoRRet_DAA5 {
            var payload: String
            init(payload: String) { self.payload = payload }
        }
        """

        let fileA = """
        import Foundation

        final class KoRA {
            func ko_a() -> KoRRet_DAA5 { fatalError() }
        }

        \(carrier)
        """

        let fileB = """
        import Foundation

        final class KoRB {
            func ko_b() -> KoRRet_DAA5 { fatalError() }
        }

        \(carrier)
        """

        try fileA.write(to: dir.appendingPathComponent("KoRA.swift"), atomically: true, encoding: .utf8)
        try fileB.write(to: dir.appendingPathComponent("KoRB.swift"), atomically: true, encoding: .utf8)

        try KoRegroupReturnWrapCarrierSync.pruneDuplicateCrossFileCarriers(in: dir)

        let keptA = try String(contentsOf: dir.appendingPathComponent("KoRA.swift"), encoding: .utf8)
        let keptB = try String(contentsOf: dir.appendingPathComponent("KoRB.swift"), encoding: .utf8)
        let defsA = KoRegroupReturnWrapCarrierSync.existingCarrierNames(in: keptA)
        let defsB = KoRegroupReturnWrapCarrierSync.existingCarrierNames(in: keptB)

        XCTAssertEqual(defsA.union(defsB), ["KoRRet_DAA5"])
        XCTAssertFalse(defsA.contains("KoRRet_DAA5") && defsB.contains("KoRRet_DAA5"))
    }
}
