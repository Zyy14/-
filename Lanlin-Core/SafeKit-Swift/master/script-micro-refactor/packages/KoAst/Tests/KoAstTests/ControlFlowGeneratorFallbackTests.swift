import XCTest
@testable import KoAst

/// 生成器内部分支 / 回退路径：每条独立单测。
final class ControlFlowGeneratorFallbackTests: XCTestCase {

    func testFallback_FS02_multiBranchUsesFS07WithLet() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.ifElse)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs02, site: site, carrierOverride: .string)
        ControlFlowTestSupport.assertContainsAll(text, ["let \(ControlFlowTestSupport.flagName): String", "ko_b()"])
    }

    func testFallback_FS08_moreThanEightBranchesUsesFS07() {
        let source = ControlFlowTestSupport.wrap("""
            if v == 0 { ko_b0() } else if v == 1 { ko_b1() } else if v == 2 { ko_b2() }
            else if v == 3 { ko_b3() } else if v == 4 { ko_b4() } else if v == 5 { ko_b5() }
            else if v == 6 { ko_b6() } else if v == 7 { ko_b7() } else { ko_b8() }
            """)
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertEqual(site.branches.count, 9)
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs08, site: site)
        ControlFlowTestSupport.assertContainsNone(text, ["UInt8"])
        XCTAssertTrue(text.contains("switch \(ControlFlowTestSupport.flagName)"))
    }

    func testFallback_FS10_notTwoBranchesUsesFS07() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.ifElseIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs10, site: site)
        ControlFlowTestSupport.assertContainsNone(text, ["_t1"])
        XCTAssertTrue(text.contains("switch \(ControlFlowTestSupport.flagName)"))
    }

    func testFallback_FS11_singleConditionUsesFS01() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs11, site: site)
        XCTAssertTrue(text.contains("switch \(ControlFlowTestSupport.flagName)"))
        ControlFlowTestSupport.assertContainsNone(text, ["case 2:"])
    }

    func testFallback_FS16_moreThanEightBranchesUsesFS17() {
        let source = ControlFlowTestSupport.wrap("""
            if v == 0 { ko_b0() } else if v == 1 { ko_b1() } else if v == 2 { ko_b2() }
            else if v == 3 { ko_b3() } else if v == 4 { ko_b4() } else if v == 5 { ko_b5() }
            else if v == 6 { ko_b6() } else if v == 7 { ko_b7() } else { ko_b8() }
            """)
        let site = ControlFlowTestSupport.collect(source)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs16, site: site)
        ControlFlowTestSupport.assertContainsNone(text, ["UInt8"])
        XCTAssertTrue(text.contains("if \(ControlFlowTestSupport.flagName)"))
    }

    func testFallback_GD02_tailWithReturnUsesGD04() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.guardBindingTailReturn)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .gd02, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["if let vc", "ko_use(vc)", "} else {"])
        ControlFlowTestSupport.assertContainsNone(text, ["switch \(ControlFlowTestSupport.flagName)"])
    }
}
