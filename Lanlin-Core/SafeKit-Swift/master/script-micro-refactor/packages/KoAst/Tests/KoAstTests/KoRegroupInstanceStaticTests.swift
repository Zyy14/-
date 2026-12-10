import XCTest
@testable import KoAst

final class KoRegroupInstanceStaticTests: XCTestCase {
    func testAnalyzerEligibleWhenBodyUsesOnlyKernel() {
        let source = """
        final class KoRC9C_1_1 {
            var ko_base: KoKernel
            init(suite: KoKernel) { self.ko_base = suite }
            func ko_mergeValues(_ app: Bool) {
                switch app {
                case true:
                    KoKernel.ko_shared.ko_b49_0.ko_set("privacy", "x")
                case false:
                    break
                }
            }
            func ko_usesHost(_ vc: UIViewController) {
                ko_base.ko_set("x", "y")
            }
        }
        """
        let dir = makeTempKoRDir(fileName: "KoRTEST_1.swift", source: source)
        let (candidates, _, _, _) = KoRegroupInstanceStaticAnalyzer.analyze(directory: dir)
        XCTAssertTrue(candidates.contains(where: { $0.typeName == "KoRC9C_1_1" && $0.methodName == "ko_mergeValues" }))
        XCTAssertFalse(candidates.contains(where: { $0.methodName == "ko_usesHost" }))
    }

    func testAnalyzerSkipsKoKernelInstanceMethods() {
        let source = """
        @objcMembers class KoKernel: NSObject {
            static let ko_shared = KoKernel()
            func ko_get(_ key: String) -> Any? { nil }
            func ko_set(_ key: String, _ value: Any?) {}
        }
        """
        let dir = makeTempKoRDir(fileName: "KoRTEST_7.swift", source: source)
        let (candidates, _, _, _) = KoRegroupInstanceStaticAnalyzer.analyze(directory: dir)
        XCTAssertFalse(candidates.contains(where: { $0.typeName == "KoKernel" }))
    }

    func testCallSyncReplacesKernelHostPropertyChain() {
        let plan = KoRegroupInstanceStaticPlan(
            entries: [
                KoRegroupInstanceStaticCandidate(
                    fileName: "T.swift",
                    typeName: "KoR461_13",
                    methodName: "ko_webHandleScript"
                ),
            ]
        )
        let dir = makeTempKoRDir(fileName: "KoRTEST_8.swift", source: "")
        try! """
        class KoKernel {
            static let ko_shared = KoKernel()
            var ko_461_13: KoR461_13!
        }
        """.write(to: dir.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
        let (_, holderTypes, _, _) = KoRegroupInstanceStaticAnalyzer.analyze(directory: dir)
        let source = """
        func f(vc: UIViewController, message: WKScriptMessage) {
            KoKernel.ko_shared.ko_461_13.ko_webHandleScript(vc, message.name, message.body)
        }
        """
        let updated = KoRegroupInstanceStaticCallSync.sync(
            source: source,
            fileName: "T.swift",
            plan: plan,
            holderPropertyTypes: holderTypes
        )
        XCTAssertTrue(updated.contains("KoR461_13.ko_webHandleScript(vc, message.name, message.body)"))
        XCTAssertFalse(updated.contains("ko_461_13.ko_webHandleScript"))
    }

    func testAnalyzerSkipsProtocolBackedClass() {
        let source = """
        protocol KoRTEST_5Protocol {
            func ko_mergeValues(_ app: Bool)
        }
        final class KoRTEST_5: KoRTEST_5Protocol {
            var ko_base: KoKernel
            init(suite: KoKernel) { self.ko_base = suite }
            func ko_mergeValues(_ app: Bool) {
                KoKernel.ko_shared.ko_b49_0.ko_set("privacy", "x")
            }
        }
        """
        let dir = makeTempKoRDir(fileName: "KoRTEST_5.swift", source: source)
        let (candidates, _, _, _) = KoRegroupInstanceStaticAnalyzer.analyze(directory: dir)
        XCTAssertFalse(candidates.contains(where: { $0.typeName == "KoRTEST_5" }))
    }

    func testAnalyzerSkipsMethodUsingSelfCapture() {
        let source = """
        final class KoRTEST_6 {
            var ko_host: KoKernel
            init(v: KoKernel) { self.ko_host = v }
            func ko_autoLogin() {
                KoKernel.ko_shared.ko_foo.ko_bar { [weak self] in
                    _ = self
                }
            }
        }
        """
        let dir = makeTempKoRDir(fileName: "KoRTEST_6.swift", source: source)
        let (candidates, _, _, _) = KoRegroupInstanceStaticAnalyzer.analyze(directory: dir)
        XCTAssertFalse(candidates.contains(where: { $0.methodName == "ko_autoLogin" }))
    }

    func testAnalyzerSkipsClosureParameter() {
        let source = """
        final class KoRA40_3 {
            var ko_core: KoKernel
            init(adapter: KoKernel) { self.ko_core = adapter }
            func ko_buy(callback: ((String) -> Void)?) {
                callback?("ok")
            }
        }
        """
        let dir = makeTempKoRDir(fileName: "KoRTEST_2.swift", source: source)
        let (candidates, _, _, _) = KoRegroupInstanceStaticAnalyzer.analyze(directory: dir)
        XCTAssertFalse(candidates.contains(where: { $0.methodName == "ko_buy" }))
    }

    func testPlannerPicksSubsetNotAll() {
        var sources: [String] = []
        for index in 0..<8 {
            sources.append(
                """
                final class KoRT\(index)_1 {
                    var ko_host: KoKernel
                    init(v: KoKernel) { self.ko_host = v }
                    func ko_method\(index)() { KoKernel.ko_shared.ko_b49_0.ko_set("k", "v") }
                }
                """
            )
        }
        let dir = makeTempKoRDir(fileName: "KoRTEST_3.swift", source: sources.joined(separator: "\n"))
        let result = KoRegroupInstanceStaticPlanner.plan(directory: dir, seed: 42)
        XCTAssertGreaterThanOrEqual(result.eligibleCount, 8)
        XCTAssertGreaterThan(result.picked.count, 0)
        XCTAssertLessThan(result.picked.count, result.eligibleCount)
    }

    func testApplicatorAddsStaticModifier() {
        let source = """
        final class KoRC9C_1_1 {
            var ko_base: KoKernel
            init(suite: KoKernel) { self.ko_base = suite }
            func ko_mergeValues(_ app: Bool) {
                KoKernel.ko_shared.ko_b49_0.ko_set("privacy", "x")
            }
        }
        """
        let dir = makeTempKoRDir(fileName: "KoRTEST_4.swift", source: source)
        let plan = KoRegroupInstanceStaticPlan(
            entries: [
                KoRegroupInstanceStaticCandidate(
                    fileName: "KoRTEST_4.swift",
                    typeName: "KoRC9C_1_1",
                    methodName: "ko_mergeValues"
                ),
            ]
        )
        var touched: Set<URL> = []
        let modified = try! KoRegroupInstanceStaticApplicator.apply(directory: dir, plan: plan, touchedURLs: &touched)
        XCTAssertEqual(modified, 1)
        let updated = try! String(contentsOf: dir.appendingPathComponent("KoRTEST_4.swift"), encoding: .utf8)
        XCTAssertTrue(updated.contains("static func ko_mergeValues"))
    }

    func testCallSyncReplacesHolderChainWithTypeQualifiedCall() {
        let plan = KoRegroupInstanceStaticPlan(
            entries: [
                KoRegroupInstanceStaticCandidate(
                    fileName: "T.swift",
                    typeName: "KoRC9C_1_1",
                    methodName: "ko_mergeValues"
                ),
            ]
        )
        let holderTypes = ["ko_c9c_1_1": "KoRC9C_1_1"]
        let source = """
        func f(holder: KoRC9C_1_1) {
            KoR4CC_12.ko_shared12.ko_c9c_1_1.ko_mergeValues(true)
        }
        """
        let updated = KoRegroupInstanceStaticCallSync.sync(
            source: source,
            fileName: "T.swift",
            plan: plan,
            holderPropertyTypes: holderTypes
        )
        XCTAssertTrue(updated.contains("KoRC9C_1_1.ko_mergeValues(true)"))
        XCTAssertFalse(updated.contains("ko_c9c_1_1.ko_mergeValues"))
        XCTAssertFalse(updated.contains(".Self.ko_mergeValues"))
    }

    func testCallSyncReplacesSingletonChainWithTypeQualifiedCall() {
        let plan = KoRegroupInstanceStaticPlan(
            entries: [
                KoRegroupInstanceStaticCandidate(
                    fileName: "T.swift",
                    typeName: "KoRDAD_4",
                    methodName: "ko_loginRootViewController"
                ),
            ]
        )
        let source = """
        func f() {
            KoRDAD_4.ko_shared.ko_loginRootViewController()
        }
        """
        let updated = KoRegroupInstanceStaticCallSync.sync(
            source: source,
            fileName: "T.swift",
            plan: plan,
            holderPropertyTypes: [:]
        )
        XCTAssertTrue(updated.contains("KoRDAD_4.ko_loginRootViewController()"))
        XCTAssertFalse(updated.contains("ko_shared.ko_loginRootViewController"))
    }

    func testCallSyncRepairsSelfInsertionWithTypeQualifiedCall() {
        let plan = KoRegroupInstanceStaticPlan(
            entries: [
                KoRegroupInstanceStaticCandidate(
                    fileName: "T.swift",
                    typeName: "KoRB4E_3",
                    methodName: "ko_simpleWebNotifyVisible"
                ),
            ]
        )
        let holderTypes = ["ko_b4e_3": "KoRB4E_3"]
        let source = """
        func f() {
            KoRFFD_9.ko_shared9.ko_b4e_3.Self.ko_simpleWebNotifyVisible(true)
        }
        """
        let updated = KoRegroupInstanceStaticCallSync.sync(
            source: source,
            fileName: "T.swift",
            plan: plan,
            holderPropertyTypes: holderTypes
        )
        XCTAssertTrue(updated.contains("KoRB4E_3.ko_simpleWebNotifyVisible(true)"))
        XCTAssertFalse(updated.contains(".Self.ko_simpleWebNotifyVisible"))
    }

    func testCallSyncLeavesTypeQualifiedCallUnchanged() {
        let plan = KoRegroupInstanceStaticPlan(
            entries: [
                KoRegroupInstanceStaticCandidate(
                    fileName: "T.swift",
                    typeName: "KoRC9C_1_1",
                    methodName: "ko_mergeValues"
                ),
            ]
        )
        let source = """
        func f() {
            KoRC9C_1_1.ko_mergeValues(true)
        }
        """
        let updated = KoRegroupInstanceStaticCallSync.sync(
            source: source,
            fileName: "T.swift",
            plan: plan,
            holderPropertyTypes: [:]
        )
        XCTAssertEqual(updated, source)
    }

    func testCallSyncRewritesKernelHostShortcutForStaticNestedMethod() {
        let plan = KoRegroupInstanceStaticPlan(
            entries: [
                KoRegroupInstanceStaticCandidate(
                    fileName: "T.swift",
                    typeName: "KoRCA7_1",
                    methodName: "ko_mergeDetail"
                ),
            ]
        )
        let source = """
        func ko_bootstrapEmitConfig() {
            KoKernel.ko_shared.ko_48c_11.ko_mergeDetail(4)
        }
        """
        let updated = KoRegroupInstanceStaticCallSync.sync(
            source: source,
            fileName: "T.swift",
            plan: plan,
            holderPropertyTypes: ["ko_48c_11": "KoR48C_11", "ko_ca7_1": "KoRCA7_1"],
            kernelHostProperties: ["ko_48c_11": "KoR48C_11"],
            nestedHolderLinks: [
                KoRegroupInstanceStaticAnalyzer.NestedHolderLink(
                    outerTypeName: "KoR48C_11",
                    nestedTypeName: "KoRCA7_1"
                ),
            ]
        )
        XCTAssertTrue(updated.contains("KoRCA7_1.ko_mergeDetail(4)"), updated)
        XCTAssertFalse(updated.contains("ko_48c_11.ko_mergeDetail"), updated)
    }

    private func makeTempKoRDir(fileName: String, source: String) -> URL {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("koast-instance-static-\(UUID().uuidString)", isDirectory: true)
        try! FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try! source.write(to: dir.appendingPathComponent(fileName), atomically: true, encoding: .utf8)
        return dir
    }
}
