import XCTest
@testable import KoAst

/// Planner 重叠 / 配额 / 入选逻辑：每条独立单测。
final class ControlFlowPlannerUnitTests: XCTestCase {

    func testPlanner_rejectsDepthIneligibleSite() {
        var site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        site = KoControlFlowSite(
            id: site.id, filePath: site.filePath, methodName: site.methodName,
            returnTypeText: site.returnTypeText,
            construct: site.construct, kind: site.kind, depth: 6,
            startLine: site.startLine, utf8Offset: site.utf8Offset,
            utf8EndOffset: site.utf8EndOffset, branches: site.branches,
            conditionCount: site.conditionCount
        )
        var planner = KoControlFlowPlanner(seed: 1)
        XCTAssertTrue(planner.buildPlans(from: [site]).plans.isEmpty)
    }

    func testPlanner_skipsOverlappingGuardAndInnerIf() {
        let source = ControlFlowTestSupport.wrap("""
            guard let x = ko_get("k") as? String else { return }
            if x == "a" { ko_a() }
            """)
        let sites = ControlFlowTestSupport.collect(source)
        XCTAssertEqual(sites.count, 2)
        var planner = KoControlFlowPlanner(seed: 99)
        let ids = Set(planner.buildPlans(from: sites).plans.map(\.site.id))
        XCTAssertLessThanOrEqual(ids.count, 1)
    }

    func testPlanner_skipsGD04WithInnerTailIf() {
        let source = ControlFlowTestSupport.guardBindingTailReturn
        let sites = ControlFlowTestSupport.collect(source)
        let guardSite = sites.first { if case .guardStmt = $0.construct { return true }; return false }!
        let innerIf = sites.first { $0.construct == .ifChain }!
        var found = false
        for seed in 0..<200 {
            var planner = KoControlFlowPlanner(seed: UInt64(seed))
            let plans = planner.buildPlans(from: sites).plans
            if plans.contains(where: { $0.patternID == .gd04 && $0.site.id == guardSite.id }),
               plans.contains(where: { $0.site.id == innerIf.id })
            {
                found = true
                break
            }
        }
        XCTAssertFalse(found)
    }

    func testPlanner_skipsGD02WithInnerTailIf() {
        let source = ControlFlowTestSupport.guardBindingTailReturn
        let sites = ControlFlowTestSupport.collect(source)
        let guardSite = sites.first { if case .guardStmt = $0.construct { return true }; return false }!
        let innerIf = sites.first { $0.construct == .ifChain }!
        var found = false
        for seed in 0..<200 {
            var planner = KoControlFlowPlanner(seed: UInt64(seed))
            let plans = planner.buildPlans(from: sites).plans
            if plans.contains(where: { $0.patternID == .gd02 && $0.site.id == guardSite.id }),
               plans.contains(where: { $0.site.id == innerIf.id })
            {
                found = true
                break
            }
        }
        XCTAssertFalse(found)
    }

    func testPlanner_respectsMaxPerMethod() {
        let source = ControlFlowTestSupport.wrap("""
            if a { ko_a() }
            if b { ko_b() }
            if c { ko_c() }
            if d { ko_d() }
            if e { ko_e() }
            if f { ko_f() }
            if g { ko_g() }
            if h { ko_h() }
            if i { ko_i() }
            if j { ko_j() }
            if k { ko_k() }
            """)
        let sites = ControlFlowTestSupport.collect(source)
        XCTAssertGreaterThanOrEqual(sites.count, 11)
        var planner = KoControlFlowPlanner(seed: 1)
        let plans = planner.buildPlans(from: sites).plans
        let perMethod = plans.filter { $0.site.methodName == "ko_test" }.count
        XCTAssertLessThanOrEqual(perMethod, ControlFlowTestSupport.cfg.maxPerMethod)
    }
}
