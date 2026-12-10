import XCTest
@testable import KoAst

/// 每条 eligibility / 采集排除规则独立单测。
final class ControlFlowEligibilityUnitTests: XCTestCase {

    private let cfg = ControlFlowTestSupport.cfg

    // MARK: - Site-level: 不采集

    func testEligibility_transformedIf_notCollected() {
        let source = ControlFlowTestSupport.wrap("""
            var _cf_flag0 = ""
            if ready { _cf_flag0 = "p1" }
            switch _cf_flag0 {
            case "p1": ko_work()
            default: break
            }
            """)
        XCTAssertTrue(ControlFlowTestSupport.collect(source).isEmpty)
    }

    func testEligibility_switchIfDirective_notCollected() {
        let source = ControlFlowTestSupport.wrap("""
            switch name {
            case "A": ko_a()
            #if DEBUG
            case "Dbg": ko_dbg()
            #endif
            default: break
            }
            """, method: "ko_dispatch")
        XCTAssertTrue(ControlFlowTestSupport.collect(source).isEmpty)
    }

    func testEligibility_switchUnknownDefault_notCollected() {
        let source = ControlFlowTestSupport.wrap("""
            switch x {
            case 1: ko_one()
            @unknown default: break
            }
            """, method: "ko_dispatch")
        XCTAssertTrue(ControlFlowTestSupport.collect(source).isEmpty)
    }

    func testEligibility_nonKoMethod_notCollected() {
        let source = """
        \(ControlFlowTestSupport.header)
        extension KoKernel {
            func helper() { if true { ko_work() } }
        }
        """
        XCTAssertTrue(ControlFlowTestSupport.collect(source).isEmpty)
    }

    func testEligibility_koObjcMethod_notCollected() {
        let source = ControlFlowTestSupport.wrap("if true { ko_work() }", method: "ko_objc_hook")
        XCTAssertTrue(ControlFlowTestSupport.collect(source).isEmpty)
    }

    func testEligibility_switchFallthrough_notCollected() {
        let source = ControlFlowTestSupport.wrap("""
            switch x {
            case 1:
                ko_one()
                fallthrough
            case 2:
                ko_two()
            default: break
            }
            """, method: "ko_sw")
        XCTAssertTrue(ControlFlowTestSupport.collect(source).isEmpty)
    }

    func testEligibility_switchWhereClause_notCollected() {
        let source = ControlFlowTestSupport.wrap("""
            switch x {
            case 1 where x > 0: ko_one()
            case 2: ko_two()
            default: break
            }
            """, method: "ko_sw")
        XCTAssertTrue(ControlFlowTestSupport.collect(source).isEmpty)
    }

    func testEligibility_switchNonLiteralCase_notCollected() {
        let source = ControlFlowTestSupport.wrap("""
            switch x {
            case someVar: ko_one()
            case 2: ko_two()
            default: break
            }
            """, method: "ko_sw")
        XCTAssertTrue(ControlFlowTestSupport.collect(source).isEmpty)
    }

    func testEligibility_switchDefaultBeforeLabeledCase_notCollected() {
        let source = ControlFlowTestSupport.wrap("""
            switch name {
            default: ko_def()
            case "A": ko_a()
            }
            """, method: "ko_dispatch")
        XCTAssertTrue(ControlFlowTestSupport.collect(source).isEmpty)
    }

    func testEligibility_ifBindingUsedInBody_notCollected() {
        let source = ControlFlowTestSupport.wrap("""
            if let code = ko_code {
                dict["code"] = code
            }
            """)
        XCTAssertTrue(ControlFlowTestSupport.collect(source).isEmpty)
    }

    // MARK: - Site-level: 采集但不可 eligible

    func testEligibility_koSplitInBranch_notEligible() {
        let source = ControlFlowTestSupport.wrap("""
            if ok { ko_work("ko-split:start") }
            """)
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertFalse(KoControlFlowEligibility.isEligibleSite(site, config: cfg))
    }

    func testEligibility_availabilityCondition_notEligible() {
        let source = ControlFlowTestSupport.wrap("if #available(iOS 15, *) { ko_new() }")
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertFalse(KoControlFlowEligibility.isEligibleSite(site, config: cfg))
    }

    func testEligibility_weakSelfCondition_notEligible() {
        let source = ControlFlowTestSupport.wrap("if [weak self] != nil { ko_weak() }")
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertFalse(KoControlFlowEligibility.isEligibleSite(site, config: cfg))
    }

    func testEligibility_dispatchQueueInBranch_notEligible() {
        let source = ControlFlowTestSupport.wrap("if ready { DispatchQueue.main.async { ko_work() } }")
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertFalse(KoControlFlowEligibility.isEligibleSite(site, config: cfg))
    }

    func testEligibility_taskInBranch_notEligible() {
        let source = ControlFlowTestSupport.wrap("if ready { Task { await ko_work() } }")
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertFalse(KoControlFlowEligibility.isEligibleSite(site, config: cfg))
    }

    func testEligibility_depthTooDeep_notEligible() {
        var site = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        site = KoControlFlowSite(
            id: site.id, filePath: site.filePath, methodName: site.methodName,
            returnTypeText: site.returnTypeText,
            construct: site.construct, kind: site.kind, depth: 6,
            startLine: site.startLine, utf8Offset: site.utf8Offset,
            utf8EndOffset: site.utf8EndOffset, branches: site.branches,
            conditionCount: site.conditionCount
        )
        XCTAssertFalse(KoControlFlowEligibility.isEligibleSite(site, config: cfg))
    }

    func testEligibility_guardTailTooLong_notEligible() {
        let lines = (1...30).map { "ko_line\($0)()" }.joined(separator: "\n        ")
        let source = ControlFlowTestSupport.wrap("""
            guard let vc = ko_vc() else { return }
            \(lines)
            """)
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertFalse(KoControlFlowEligibility.isEligibleSite(site, config: cfg))
    }

    // MARK: - Pattern-level

    func testEligibility_returnInBranch_blocksSwitchDispatch() {
        let source = ControlFlowTestSupport.wrap("""
            if mode == "a" {
                return
            } else {
                ko_b()
            }
            """)
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertFalse(KoControlFlowEligibility.pattern(.fs07, canApplyTo: site, config: cfg))
        XCTAssertTrue(KoControlFlowEligibility.pattern(.fs17, canApplyTo: site, config: cfg))
    }

    func testEligibility_outerLetAssign_blocksSwitchDispatch() {
        let site = ControlFlowTestSupport.collect(ControlFlowTestSupport.letAssignIfElse)[0]
        for pattern in [KoControlFlowPatternID.fs01, .fs02, .fs07, .fs08, .fs10, .fs11, .fs12] {
            XCTAssertFalse(
                KoControlFlowEligibility.pattern(pattern, canApplyTo: site, config: cfg),
                pattern.rawValue
            )
        }
        XCTAssertFalse(KoControlFlowEligibility.pattern(.fs17, canApplyTo: site, config: cfg))
    }

    func testEligibility_matchedBoolLetAssign_inWhile_notEligible() {
        let source = ControlFlowTestSupport.wrap("""
            var bi = branchTable.count - 1
            while bi >= 0 {
                let row = branchTable[bi]
                let matched: Bool
                if row[0] == "__default__" {
                    matched = rawTag.count == 0
                } else {
                    matched = rawTag == row[0]
                }
                if matched {
                    outSdk = row[1]
                } else {
                    bi = bi - 1
                }
            }
            """, method: "ko_attrib")
        let sites = ControlFlowTestSupport.collect(source)
        let assignSite = sites.first {
            $0.branches.contains { $0.bodySource.contains("matched =") }
        }
        XCTAssertNotNil(assignSite)
        XCTAssertFalse(KoControlFlowEligibility.isEligibleSite(assignSite!, config: cfg))
        XCTAssertFalse(KoControlFlowEligibility.pattern(.fs02, canApplyTo: assignSite!, config: cfg))
        XCTAssertFalse(KoControlFlowEligibility.pattern(.fs07, canApplyTo: assignSite!, config: cfg))
    }

    func testEligibility_breakInBranch_blocksSwitchDispatch() {
        let source = ControlFlowTestSupport.wrap("""
            repeat {
                if byte == 0 {
                    break
                }
                ko_step()
            } while running
            """)
        let site = ControlFlowTestSupport.collect(source)[0]
        for pattern in [KoControlFlowPatternID.fs01, .fs02, .fs07, .fs12] {
            XCTAssertFalse(
                KoControlFlowEligibility.pattern(pattern, canApplyTo: site, config: cfg),
                pattern.rawValue
            )
        }
        XCTAssertTrue(KoControlFlowEligibility.pattern(.fs13, canApplyTo: site, config: cfg))
    }

    func testEligibility_guardBreakElse_blocksGD01_allowsGD03() {
        let source = ControlFlowTestSupport.wrap("""
            while running {
                guard ok else {
                    break
                }
                ko_step()
            }
            """)
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertFalse(KoControlFlowEligibility.pattern(.gd01, canApplyTo: site, config: cfg))
        XCTAssertTrue(KoControlFlowEligibility.pattern(.gd03, canApplyTo: site, config: cfg))
    }

    func testEligibility_pipeBindingScope_blocksFS11() {
        let source = ControlFlowTestSupport.wrap("""
            if let v = ko_get("v") as? String, !v.isEmpty {
                ko_pipe()
            }
            """)
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertTrue(KoControlFlowEligibility.isEligibleSite(site, config: cfg))
        XCTAssertFalse(KoControlFlowEligibility.pattern(.fs11, canApplyTo: site, config: cfg))
    }

    func testEligibility_guardComplexElse_blocksGD01GD03() {
        let source = ControlFlowTestSupport.wrap("""
            guard ok else {
                ko_cleanup()
                return
            }
            ko_after()
            """)
        let site = ControlFlowTestSupport.collect(source)[0]
        XCTAssertFalse(KoControlFlowEligibility.pattern(.gd01, canApplyTo: site, config: cfg))
        XCTAssertFalse(KoControlFlowEligibility.pattern(.gd03, canApplyTo: site, config: cfg))
        XCTAssertTrue(KoControlFlowEligibility.pattern(.gd04, canApplyTo: site, config: cfg))
    }

    func testEligibility_boolCarrier_onlySingleBranchOrGuard() {
        let multi = ControlFlowTestSupport.collect(ControlFlowTestSupport.ifElse)[0]
        XCTAssertFalse(KoControlFlowCarrierRegistry.eligible(for: .fs07, site: multi).contains(.bool))
        let single = ControlFlowTestSupport.collect(ControlFlowTestSupport.simpleIf)[0]
        XCTAssertTrue(KoControlFlowCarrierRegistry.eligible(for: .fs01, site: single).contains(.bool))
    }
}
