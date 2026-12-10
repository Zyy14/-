import XCTest
@testable import KoAst

/// 25 种 Pattern：每种独立单测（改写形状 + 分支体保留 + 可解析）。
final class ControlFlowPerPatternTests: XCTestCase {

  // MARK: - FS01–FS06 single-branch / carrier

    func testPattern_FS01_varStringIfAssignSwitch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs01, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["var \(ControlFlowTestSupport.flagName)", "switch \(ControlFlowTestSupport.flagName)", "ko_work()", "default:"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs01, in: text)
        ControlFlowTestSupport.assertParses(ControlFlowTestSupport.apply(pattern: .fs01, source: ControlFlowTestSupport.simpleIf, site: site)!)
    }

    func testPattern_FS02_letStringIfElseSwitch_singleBranch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(
            pattern: .fs02, site: site, carrierOverride: .string
        )
        ControlFlowTestSupport.assertContainsAll(text, ["let \(ControlFlowTestSupport.flagName): String", "} else {", "switch"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs02, in: text)
        // then/else 必须用不同哨兵；同值会导致条件为假仍命中业务 case（IAP loading 卡死）
        XCTAssertEqual(ControlFlowTestSupport.sentinels(for: .fs02, site: site).count, 2)
        ControlFlowTestSupport.assertContainsAll(text, [
            "\(ControlFlowTestSupport.flagName) = \"s0\"",
            "\(ControlFlowTestSupport.flagName) = \"s1\"",
        ])
    }

    func testPattern_FS03_stringStateSwitch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs03, site: site, carrierOverride: .string)
        ControlFlowTestSupport.assertContainsAll(text, ["var \(ControlFlowTestSupport.flagName)", "switch"])
        ControlFlowTestSupport.assertContainsNone(text, ["enum "])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs03, in: text)
    }

    func testPattern_FS04_intCodeSwitch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs04, site: site, carrierOverride: .int)
        ControlFlowTestSupport.assertContainsAll(text, ["var \(ControlFlowTestSupport.flagName): Int", "switch"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs04, in: text)
    }

    func testPattern_FS05_optionalStringIfLetInnerSwitch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs05, site: site, carrierOverride: .string)
        ControlFlowTestSupport.assertContainsAll(text, ["var \(ControlFlowTestSupport.flagName): String?", "if let \(ControlFlowTestSupport.flagName)", "switch"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs05, in: text)
    }

    func testPattern_FS06_stringArrayForSwitch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs06, site: site, carrierOverride: .stringArray)
        ControlFlowTestSupport.assertContainsAll(text, ["var \(ControlFlowTestSupport.flagName): [String]", "for _cf_item in", "switch _cf_item"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs06, in: text)
    }

  // MARK: - FS07–FS12 multi-branch / pipe

    func testPattern_FS07_multiBranchKeySwitch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.ifElse)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs07, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["switch \(ControlFlowTestSupport.flagName)", "ko_a()", "ko_b()", "default:"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs07, in: text)
    }

    func testPattern_FS08_bitmaskSwitch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.ifElse)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs08, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["UInt8", "|=", "case 1:", "case 2:"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs08, in: text)
    }

    func testPattern_FS09_pathStringSwitch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.ifElse)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs09, site: site, carrierOverride: .string)
        ControlFlowTestSupport.assertContainsAll(text, ["switch \(ControlFlowTestSupport.flagName)", "ko_a()", "ko_b()"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs09, in: text)
    }

    func testPattern_FS10_tupleIfElseDispatch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.ifElse)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs10, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["_t1", "_t2", "if \(ControlFlowTestSupport.flagName)_t1", "} else {", "ko_a()", "ko_b()"])
        ControlFlowTestSupport.assertContainsNone(text, ["switch ("])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs10, in: text)
    }

    func testPattern_FS11_pipeStageSwitch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.pipeIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs11, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["var \(ControlFlowTestSupport.flagName) = 0", "ko_ready()", "case 2:", "ko_pipe()"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs11, in: text)
    }

    func testPattern_FS12_switchDispatchNoDefer() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs12, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["switch \(ControlFlowTestSupport.flagName)"])
        ControlFlowTestSupport.assertContainsNone(text, ["defer {"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs12, in: text)
    }

  // MARK: - FS13–FS19 if-dispatch

    func testPattern_FS13_stringIfCompareDispatch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs13, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["if \(ControlFlowTestSupport.flagName)", "ko_work()"])
        ControlFlowTestSupport.assertContainsNone(text, ["switch \(ControlFlowTestSupport.flagName)"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs13, in: text)
    }

    func testPattern_FS14_intIfCompareDispatch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs14, site: site, carrierOverride: .int)
        ControlFlowTestSupport.assertContainsAll(text, ["var \(ControlFlowTestSupport.flagName): Int", "if \(ControlFlowTestSupport.flagName)"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs14, in: text)
    }

    func testPattern_FS15_intStateIfCompare() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs15, site: site, carrierOverride: .int)
        ControlFlowTestSupport.assertContainsAll(text, ["if \(ControlFlowTestSupport.flagName) ==", "ko_work()"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs15, in: text)
    }

    func testPattern_FS16_bitmaskIfBitTestChain() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.ifElse)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs16, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["& 1 != 0", "} else {", "ko_b()"])
        ControlFlowTestSupport.assertContainsNone(text, ["switch \(ControlFlowTestSupport.flagName)"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs16, in: text)
    }

    func testPattern_FS17_pathKeyIfCompare_finalElse() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.ifElse)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs17, site: site, carrierOverride: .string)
        ControlFlowTestSupport.assertContainsAll(text, ["ko_a()", "ko_b()", "} else {"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs17, in: text)
    }

    func testPattern_FS18_optionalIfLetCompare() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs18, site: site, carrierOverride: .string)
        ControlFlowTestSupport.assertContainsAll(text, ["var \(ControlFlowTestSupport.flagName): String?", "if let \(ControlFlowTestSupport.flagName)"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs18, in: text)
    }

    func testPattern_FS19_ifCompareNoDefer() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .fs19, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["if \(ControlFlowTestSupport.flagName)"])
        ControlFlowTestSupport.assertContainsNone(text, ["defer {", "switch \(ControlFlowTestSupport.flagName)"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .fs19, in: text)
    }

  // MARK: - GD01–GD04 guard

    func testPattern_GD01_boolGuardSwitchTailOutside() {
        let source = ControlFlowTestSupport.guardBool
        let site = ControlFlowTestSupport.collect(source)[0]
        let applied = ControlFlowTestSupport.apply(pattern: .gd01, source: source, site: site)!
        ControlFlowTestSupport.assertContainsAll(applied, ["switch \(ControlFlowTestSupport.flagName)", "ko_after()"])
        let switchLine = applied.components(separatedBy: "\n").firstIndex { $0.contains("switch \(ControlFlowTestSupport.flagName)") }!
        let afterLine = applied.components(separatedBy: "\n").firstIndex { $0.contains("ko_after()") }!
        XCTAssertGreaterThan(afterLine, switchLine)
    }

    func testPattern_GD02_guardBindingTailInsideSwitch() {
        let source = ControlFlowTestSupport.guardBinding
        let site = ControlFlowTestSupport.collect(source)[0]
        let applied = ControlFlowTestSupport.apply(pattern: .gd02, source: source, site: site)!
        ControlFlowTestSupport.assertContainsAll(applied, ["if let vc", "switch \(ControlFlowTestSupport.flagName)", "ko_use(vc)"])
        ControlFlowTestSupport.assertContainsNone(applied, ["guard let vc"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .gd02, in: applied)
    }

    func testPattern_GD03_boolGuardCompareTailOutside() {
        let source = ControlFlowTestSupport.guardBool
        let site = ControlFlowTestSupport.collect(source)[0]
        let applied = ControlFlowTestSupport.apply(pattern: .gd03, source: source, site: site)!
        ControlFlowTestSupport.assertContainsAll(applied, ["guard \(ControlFlowTestSupport.flagName)", "ko_after()"])
        ControlFlowTestSupport.assertContainsNone(applied, ["guard ko_flag else"])
    }

    func testPattern_GD04_plainIfElseTailInside() {
        let source = ControlFlowTestSupport.guardBinding
        let site = ControlFlowTestSupport.collect(source)[0]
        let applied = ControlFlowTestSupport.apply(pattern: .gd04, source: source, site: site)!
        ControlFlowTestSupport.assertContainsAll(applied, ["if let vc", "ko_use(vc)", "} else {"])
        ControlFlowTestSupport.assertContainsNone(applied, ["guard let vc"])
        XCTAssertEqual(applied.components(separatedBy: "ko_use(vc)").count - 1, 1)
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .gd04, in: applied)
    }

  // MARK: - SW01–SW02 switch

    func testPattern_SW01_switchToIfKeyPlusSwitch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.switchABDefault)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .sw01, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["name == \"A\"", "name == \"B\"", "switch \(ControlFlowTestSupport.flagName)", "ko_a()", "ko_b()", "ko_def()"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .sw01, in: text)
    }

    func testPattern_SW02_switchToIfKeyPlusIfCompare() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.switchADefault)[0]
        let text = ControlFlowTestSupport.rewriteSource(pattern: .sw02, site: site)
        ControlFlowTestSupport.assertContainsAll(text, ["ko_a()", "ko_def()", "} else {"])
        ControlFlowTestSupport.assertContainsNone(text, ["switch \(ControlFlowTestSupport.flagName)"])
        ControlFlowTestSupport.assertPreservesBodies(site: site, pattern: .sw02, in: text)
    }

    func testPattern_switchCaseEmptyBody_emitsBreak() {
        let source = ControlFlowTestSupport.wrap("if ready { }")
        guard let site = ControlFlowTestSupport.collect(source).first else {
            XCTFail("no site")
            return
        }
        XCTAssertTrue(
            site.branches.first?.bodySource.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ?? false
        )
        let patterns: [KoControlFlowPatternID] = [.fs01, .fs02, .fs03, .fs04, .fs05]
        for pattern in patterns {
            let text = ControlFlowTestSupport.rewriteSource(
                pattern: pattern,
                site: site,
                carrierOverride: .string
            )
            XCTAssertTrue(text.contains("break"), "\(pattern.rawValue) should emit break for empty case")
            ControlFlowTestSupport.assertParses(text, pattern.rawValue)
        }
    }
}
