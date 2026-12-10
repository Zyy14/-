import XCTest
@testable import KoAst

/// UTF-8 贴片范围 / consumed 计数：每条独立单测。
final class ControlFlowModelsUnitTests: XCTestCase {

    func testReplacementRange_GD01_replacesGuardOnly() {
        let source = ControlFlowTestSupport.guardBool
        let site = ControlFlowTestSupport.collect(source)[0]
        guard case .guardStmt(_, _, let guardEnd) = site.construct else {
            XCTFail("expected guard")
            return
        }
        let range = site.replacementUtf8Range(for: .gd01)
        XCTAssertEqual(range.lowerBound, site.utf8Offset)
        XCTAssertEqual(range.upperBound, guardEnd)
        XCTAssertLessThan(range.upperBound, site.utf8EndOffset)
    }

    func testReplacementRange_GD03_replacesGuardOnly() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.guardBool)[0]
        guard case .guardStmt(_, _, let guardEnd) = site.construct else {
            XCTFail("expected guard")
            return
        }
        let range = site.replacementUtf8Range(for: .gd03)
        XCTAssertEqual(range.upperBound, guardEnd)
    }

    func testReplacementRange_GD04_replacesGuardAndTail() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.guardBinding)[0]
        let range = site.replacementUtf8Range(for: .gd04)
        XCTAssertEqual(range, site.utf8Range)
    }

    func testOverlapRange_guardCoversStatementNotTail() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.guardBinding)[0]
        guard case .guardStmt(_, _, let guardEnd) = site.construct else {
            XCTFail("expected guard")
            return
        }
        XCTAssertEqual(site.overlapUtf8Range.upperBound, guardEnd)
        XCTAssertLessThan(guardEnd, site.utf8EndOffset)
    }

    func testConsumedBlockItemCount_GD02_includesTail() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.guardBinding)[0]
        let plan = ControlFlowTestSupport.plan(pattern: .gd02, site: site)
        guard case .guardStmt(_, let tail, _) = site.construct else {
            XCTFail("expected guard")
            return
        }
        XCTAssertEqual(KoControlFlowPatternApply.consumedBlockItemCount(plan: plan), 1 + tail.count)
    }

    func testConsumedBlockItemCount_GD04_includesTail() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.guardBinding)[0]
        let plan = ControlFlowTestSupport.plan(pattern: .gd04, site: site)
        guard case .guardStmt(_, let tail, _) = site.construct else {
            XCTFail("expected guard")
            return
        }
        XCTAssertEqual(KoControlFlowPatternApply.consumedBlockItemCount(plan: plan), 1 + tail.count)
    }

    func testConsumedBlockItemCount_simpleIf_isOne() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let plan = ControlFlowTestSupport.plan(pattern: .fs01, site: site)
        XCTAssertEqual(KoControlFlowPatternApply.consumedBlockItemCount(plan: plan), 1)
    }

    func testSentinelCount_GD01_isTwo() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.guardBool)[0]
        XCTAssertEqual(KoControlFlowPatternApply.sentinelCount(pattern: .gd01, site: site), 2)
    }
}
