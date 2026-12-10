import SwiftParser
import XCTest
@testable import KoAst

/// 语义审计：分支体 / guard tail 不得静默丢失（不一定触发编译错误）。
final class ControlFlowSemanticAuditTests: XCTestCase {

    private let cfg = KoControlFlowTransformConfig.fallback
    private let flagName = "_cf_audit0"

    // MARK: - 分支体保留

    func testAllApplicablePatternsPreserveMeaningfulBranchLines() {
        for fixture in AuditFixture.allCases {
            let source = fixture.source
            let sites = collect(source)
            XCTAssertFalse(sites.isEmpty, fixture.rawValue)
            let site = fixture.pickSite(from: sites)

            for pattern in fixture.applicablePatterns {
                XCTAssertTrue(
                    KoControlFlowEligibility.pattern(pattern, canApplyTo: site, config: cfg),
                    "\(fixture.rawValue) × \(pattern.rawValue)"
                )
                let sentinels = Self.sentinels(for: pattern, site: site)
                let carrier = KoControlFlowCarrierRegistry.eligible(for: pattern, site: site).first ?? .string
                let plan = KoControlFlowPlan(
                    site: site,
                    patternID: pattern,
                    flagName: flagName,
                    sentinels: sentinels,
                    carrierKind: carrier
                )
                guard let rewritten = KoControlFlowPatternApply.rewriteSource(plan: plan) else {
                    XCTFail("rewrite nil: \(fixture.rawValue) × \(pattern.rawValue)")
                    continue
                }

                let expectedLines = Self.linesToPreserve(from: site, pattern: pattern)
                for line in expectedLines {
                    XCTAssertTrue(
                        rewritten.contains(line),
                        "missing `\(line)` in \(fixture.rawValue) × \(pattern.rawValue)"
                    )
                }
            }
        }
    }

    func testGD04GuardTailAppearsOnce() {
        let source = """
        import UIKit
        class KoKernel {}
        extension KoKernel {
            func ko_nav() {
                guard let vc = ko_loginVc() else { return }
                ko_stepOne(vc)
                ko_stepTwo(vc)
            }
        }
        """
        let site = collect(source)[0]
        let applied = apply(pattern: .gd04, source: source, site: site, sentinels: ["ok"])!
        XCTAssertEqual(applied.components(separatedBy: "ko_stepOne(vc)").count - 1, 1)
        XCTAssertEqual(applied.components(separatedBy: "ko_stepTwo(vc)").count - 1, 1)
    }

    func testPlannerSkipsInnerSiteWhenGD04ConsumesTail() {
        let source = """
        import UIKit
        class KoKernel {}
        extension KoKernel {
            func ko_nav() {
                guard let vc = ko_loginVc(),
                      let app = UIApplication.shared.delegate as? AppDelegate else { return }
                if ko_review() {
                    ko_teardown(vc)
                    return
                }
                ko_open(vc, app)
            }
        }
        """
        let sites = collect(source)
        XCTAssertEqual(sites.count, 2)
        let guardSite = sites.first { $0.construct.isGuard }!
        let innerSite = sites.first { $0.construct == .ifChain }!

        var foundOverlap = false
        for seed in 0..<200 {
            var planner = KoControlFlowPlanner(seed: UInt64(seed))
            let plans = planner.buildPlans(from: sites).plans
            if plans.contains(where: { $0.patternID == .gd04 && $0.site.id == guardSite.id }),
               plans.contains(where: { $0.site.id == innerSite.id })
            {
                foundOverlap = true
                break
            }
        }
        XCTAssertFalse(foundOverlap, "GD04 与 tail 内 if 不得同时入选")
    }

    func testLetAssignBlocksSwitchDispatchPatterns() {
        let source = """
        import UIKit
        class KoKernel {}
        extension KoKernel {
            func ko_post(_ path: String) {
                let url: String
                if path.hasPrefix("http") {
                    url = path
                } else {
                    url = "https://x/" + path
                }
                ko_send(url)
            }
        }
        """
        let site = collect(source)[0]
        let switchPatterns: [KoControlFlowPatternID] = [
            .fs01, .fs07, .fs08, .fs09, .fs10, .fs11, .fs12,
        ]
        for pattern in switchPatterns {
            XCTAssertFalse(
                KoControlFlowEligibility.pattern(pattern, canApplyTo: site, config: cfg),
                "\(pattern.rawValue) must not apply when branches assign outer let"
            )
        }
        XCTAssertTrue(KoControlFlowEligibility.pattern(.fs17, canApplyTo: site, config: cfg))
    }

    func testSwitchDefaultBeforeLabeledCaseNotCollected() {
        let source = """
        import UIKit
        class KoKernel {}
        extension KoKernel {
            func ko_bad(_ name: String) {
                switch name {
                default:
                    ko_def()
                case "A":
                    ko_a()
                }
            }
        }
        """
        XCTAssertTrue(collect(source).isEmpty)
    }

    func testSW02DefaultCaseUsesFinalElseDispatch() {
        let source = """
        import UIKit
        class KoKernel {}
        extension KoKernel {
            func ko_dispatch(_ name: String) {
                switch name {
                case "A":
                    ko_a()
                default:
                    ko_def()
                }
            }
        }
        """
        let site = collect(source)[0]
        let text = rewrite(pattern: .sw02, site: site, sentinels: ["s0", "s1"])!
        XCTAssertTrue(text.contains("ko_a()"))
        XCTAssertTrue(text.contains("ko_def()"))
        XCTAssertTrue(text.contains("} else {"))
        XCTAssertFalse(text.contains("} else if _cf_audit0"))
    }

    // MARK: - Helpers

    private enum AuditFixture: String, CaseIterable {
        case simpleIf
        case ifElse
        case ifElseIf
        case pipeIf
        case guardBinding
        case guardBool
        case switchTwoCase

        var source: String {
            switch self {
            case .simpleIf:
                return wrap("if ready { ko_work() }")
            case .ifElse:
                return wrap("""
                if mode == "a" {
                    ko_a()
                } else {
                    ko_b()
                }
                """)
            case .ifElseIf:
                return wrap("""
                if scene == "login" {
                    ko_login()
                } else if scene == "web" {
                    ko_web()
                } else {
                    ko_simple()
                }
                """)
            case .pipeIf:
                return wrap("if ko_ready(), ko_hasWork() { ko_pipe() }")
            case .guardBinding:
                return wrap("""
                guard let vc = ko_vc() else { return }
                ko_use(vc)
                """)
            case .guardBool:
                return wrap("""
                guard ok else { return }
                ko_after()
                """)
            case .switchTwoCase:
                return wrap("""
                switch name {
                case "A":
                    ko_a()
                default:
                    ko_def()
                }
                """)
            }
        }

        var applicablePatterns: Set<KoControlFlowPatternID> {
            switch self {
            case .simpleIf:
                [.fs01, .fs03, .fs13, .fs14, .fs15, .fs18, .fs19]
            case .ifElse:
                [.fs07, .fs08, .fs10, .fs16, .fs17]
            case .ifElseIf:
                [.fs07, .fs08, .fs16, .fs17]
            case .pipeIf:
                [.fs11, .fs13]
            case .guardBinding:
                [.gd02, .gd04]
            case .guardBool:
                [.gd01, .gd03, .gd04]
            case .switchTwoCase:
                [.sw01, .sw02]
            }
        }

        func pickSite(from sites: [KoControlFlowSite]) -> KoControlFlowSite {
            sites[0]
        }

        private func wrap(_ body: String) -> String {
            """
            import UIKit
            class KoKernel {}
            extension KoKernel {
                func ko_test() {
                    \(body)
                }
            }
            """
        }
    }

    private static func linesToPreserve(
        from site: KoControlFlowSite,
        pattern: KoControlFlowPatternID
    ) -> [String] {
        var lines: [String] = []
        for branch in site.branches {
            lines.append(contentsOf: meaningfulCodeLines(branch.bodySource, isSwitch: site.construct.isSwitch))
        }
        if case .guardStmt(_, let tail, _) = site.construct,
           pattern == .gd02 || pattern == .gd04
        {
            for tailSource in tail {
                lines.append(contentsOf: meaningfulCodeLines(tailSource, isSwitch: false))
            }
        }
        return Array(Set(lines))
    }

    private static func meaningfulCodeLines(_ source: String, isSwitch: Bool) -> [String] {
        source.components(separatedBy: "\n")
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { line in
                guard !line.isEmpty else { return false }
                if line == "{" || line == "}" { return false }
                if isSwitch && line == "break" { return false }
                return line.contains("(") || line.contains("=") || line.hasPrefix("return")
            }
    }

    private static func sentinels(for pattern: KoControlFlowPatternID, site: KoControlFlowSite) -> [String] {
        let count = KoControlFlowPatternApply.sentinelCount(pattern: pattern, site: site)
        if pattern == .gd01 || pattern == .gd03 { return ["pass", "fail"] }
        return (0..<count).map { "s\($0)" }
    }

    private func collect(_ source: String) -> [KoControlFlowSite] {
        KoControlFlowSiteCollector.collect(from: KoSourceFile(
            url: URL(fileURLWithPath: "/tmp/KoAudit.swift"),
            relativePath: "KoAudit.swift",
            text: source
        ))
    }

    @discardableResult
    private func rewrite(
        pattern: KoControlFlowPatternID,
        site: KoControlFlowSite,
        sentinels: [String]
    ) -> String? {
        let carrier = KoControlFlowCarrierRegistry.eligible(for: pattern, site: site).first ?? .string
        let plan = KoControlFlowPlan(
            site: site,
            patternID: pattern,
            flagName: flagName,
            sentinels: sentinels,
            carrierKind: carrier
        )
        return KoControlFlowPatternApply.rewriteSource(plan: plan)
    }

    @discardableResult
    private func apply(
        pattern: KoControlFlowPatternID,
        source: String,
        site: KoControlFlowSite,
        sentinels: [String]
    ) -> String? {
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "/tmp/KoAudit.swift"),
            relativePath: "KoAudit.swift",
            text: source
        )
        let carrier = KoControlFlowCarrierRegistry.eligible(for: pattern, site: site).first ?? .string
        let plan = KoControlFlowPlan(
            site: site,
            patternID: pattern,
            flagName: flagName,
            sentinels: sentinels,
            carrierKind: carrier
        )
        guard KoControlFlowPatternApply.rewrite(plan: plan) != nil else { return nil }
        return KoControlFlowApplicator.apply(file: file, plans: [plan])
    }
}

private extension KoControlFlowConstruct {
    var isSwitch: Bool {
        if case .switchExpr = self { return true }
        return false
    }

    var isGuard: Bool {
        if case .guardStmt = self { return true }
        return false
    }
}
