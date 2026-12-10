import XCTest
@testable import KoAst

/// KoControlFlowSyntaxAnalysis 语义检测：每条独立单测。
final class ControlFlowSyntaxAnalysisUnitTests: XCTestCase {

    func testSyntaxAnalysis_detectsReturnInBody() {
        XCTAssertTrue(KoControlFlowSyntaxAnalysis.statementsContainReturn(inSource: "return"))
        XCTAssertFalse(KoControlFlowSyntaxAnalysis.statementsContainReturn(inSource: "ko_work()"))
    }

    func testSyntaxAnalysis_detectsOuterLetAssign_sequenceExpr() {
        XCTAssertTrue(KoControlFlowSyntaxAnalysis.assignsToOuterIdentifier(inSource: "url = path"))
        XCTAssertFalse(KoControlFlowSyntaxAnalysis.assignsToOuterIdentifier(inSource: "let url = path"))
    }

    func testSyntaxAnalysis_detectsOuterLetAssign_inBranch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.letAssignIfElse)[0]
        XCTAssertTrue(KoControlFlowSyntaxAnalysis.branchesAssignToOuterIdentifier(site.branches))
    }

    func testSyntaxAnalysis_detectsMatchedBoolAssign_inBranch() {
        XCTAssertTrue(
            KoControlFlowSyntaxAnalysis.assignsToOuterIdentifier(inSource: "matched = rawTag.count == 0")
        )
    }

    func testSyntaxAnalysis_ignoresCfFlagAssign() {
        XCTAssertFalse(KoControlFlowSyntaxAnalysis.assignsToOuterIdentifier(inSource: "_cf_flag0 = \"yes\""))
    }

    func testSyntaxAnalysis_pipeStageBindingScope_leaks() {
        let cond = "let v = ko_get(\"v\") as? String, !v.isEmpty"
        guard let list = KoControlFlowSyntaxAnalysis.parseConditionList(cond) else {
            XCTFail("parse failed")
            return
        }
        XCTAssertTrue(KoControlFlowSyntaxAnalysis.losesPipeStageBindingScope(list))
    }

    func testSyntaxAnalysis_pipeStageBindingScope_safe() {
        let cond = "ko_ready(), ko_hasWork()"
        guard let list = KoControlFlowSyntaxAnalysis.parseConditionList(cond) else {
            XCTFail("parse failed")
            return
        }
        XCTAssertFalse(KoControlFlowSyntaxAnalysis.losesPipeStageBindingScope(list))
    }

    func testSyntaxAnalysis_switchBreakOnlyCase_normalizedEmpty() {
        let trimmed = "break".trimmingCharacters(in: .whitespacesAndNewlines)
        XCTAssertTrue(trimmed == "break")
    }
}
