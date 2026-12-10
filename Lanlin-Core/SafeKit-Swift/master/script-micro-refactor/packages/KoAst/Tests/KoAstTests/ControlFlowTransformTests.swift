import SwiftParser
import SwiftSyntax
import XCTest
@testable import KoAst

/// 确定性全覆盖：Pattern × Site × 改写分支 × 采集排除，不依赖随机 seed 抽样。
final class ControlFlowTransformTests: XCTestCase {

    // MARK: - 确定性全覆盖矩阵（核心）

    /// 每个 Pattern 至少映射到一个 fixture；新增 Pattern 必须更新 `SiteFixture.applicablePatterns`。
    func testExhaustiveMatrixDeclaresAllPatterns() {
        let covered = Set(SiteFixture.allCases.flatMap(\.applicablePatterns))
        XCTAssertEqual(covered, Set(KoControlFlowPatternID.allCases))
    }

    /// 15 Pattern × 11 Fixture = 165 组合，逐一验证 eligibility 与（可应用时）rewrite + apply + parse。
    func testExhaustivePatternSiteMatrix() {
        let cfg = KoControlFlowTransformConfig.fallback
        var appliedCount = 0

        for fixture in SiteFixture.allCases {
            let source = fixture.source(in: self)
            let sites = collect(source)
            XCTAssertFalse(sites.isEmpty, "fixture \(fixture.rawValue) collected no sites")
            let site = fixture.pickSite(from: sites)

            for pattern in KoControlFlowPatternID.allCases {
                let shouldApply = fixture.applicablePatterns.contains(pattern)
                let canApply = KoControlFlowEligibility.pattern(pattern, canApplyTo: site, config: cfg)
                XCTAssertEqual(
                    canApply,
                    shouldApply,
                    "pattern eligibility mismatch: \(fixture.rawValue) × \(pattern.rawValue)"
                )

                guard shouldApply else { continue }
                XCTAssertTrue(
                    KoControlFlowEligibility.isEligibleSite(site, config: cfg),
                    "fixture \(fixture.rawValue) must be eligible for \(pattern.rawValue)"
                )

                let sentinels = Self.sentinels(for: pattern, site: site)
                XCTAssertEqual(
                    sentinels.count,
                    KoControlFlowPatternApply.sentinelCount(pattern: pattern, site: site),
                    "sentinel count \(fixture.rawValue) × \(pattern.rawValue)"
                )

                let plan = KoControlFlowPlan(
                    site: site,
                    patternID: pattern,
                    flagName: Self.testFlagName,
                    sentinels: sentinels,
                    carrierKind: Self.testCarrierKind(for: pattern, site: site)
                )
                XCTAssertNotNil(
                    KoControlFlowPatternApply.rewrite(plan: plan),
                    "rewrite nil: \(fixture.rawValue) × \(pattern.rawValue)"
                )

                let applied = applyDeterministic(
                    pattern: pattern,
                    source: source,
                    site: site,
                    sentinels: sentinels,
                    relativePath: "KoTest.swift"
                )
                XCTAssertNotNil(applied, "apply nil: \(fixture.rawValue) × \(pattern.rawValue)")
                XCTAssertFalse(
                    Parser.parse(source: applied!).hasError,
                    "parse error: \(fixture.rawValue) × \(pattern.rawValue)"
                )
                appliedCount += 1
            }
        }

        let expectedApplied = SiteFixture.allCases.reduce(0) { $0 + $1.applicablePatterns.count }
        XCTAssertEqual(appliedCount, expectedApplied, "expected all applicable pattern×fixture combinations")
    }

    /// 生成器内部分支：每条独立路径都必须产出可解析代码。
    func testExhaustiveGenerateBranchPaths() {
        // FS02 单分支 let（非 else-if 链）
        let fs02Single = collect(simpleIfSource("flag", body: "ko_on()"))[0]
        let fs02SingleText = rewriteText(pattern: .fs02, site: fs02Single, sentinels: ["hit", "miss"], carrierKind: .string)
        XCTAssertTrue(fs02SingleText.contains("let _cf_test0: String"))
        XCTAssertTrue(fs02SingleText.contains("} else {"))
        XCTAssertTrue(fs02SingleText.contains("_cf_test0 = \"miss\""))
        XCTAssertFalse(fs02SingleText.contains("else if"))

        // FS02 多分支走 FS07(useLet:)
        let fs02Multi = collect(ifElseSource("flag", then: "ko_on()", elseBody: "ko_off()"))[0]
        let fs02MultiText = rewriteText(pattern: .fs02, site: fs02Multi, sentinels: ["hit", "miss"], carrierKind: .string)
        XCTAssertTrue(fs02MultiText.contains("let _cf_test0: String"))
        XCTAssertTrue(fs02MultiText.contains("ko_off()"))

        // FS08 三分支 bitmask
        let fs08Three = collect(ifElseIfSource)[0]
        let fs08ThreeText = rewriteText(pattern: .fs08, site: fs08Three, sentinels: ["m0", "m1", "m2"])
        XCTAssertTrue(fs08ThreeText.contains("|="))
        XCTAssertTrue(fs08ThreeText.contains("case 4:"))

        // FS08 超 8 分支回退 FS07（直接 rewrite，不依赖 planner）
        let fs08NineSite = collect(nineBranchIfSource)[0]
        XCTAssertEqual(fs08NineSite.branches.count, 9)
        let fs08NineText = rewriteText(
            pattern: .fs08,
            site: fs08NineSite,
            sentinels: (0..<9).map { "s\($0)" }
        )
        XCTAssertFalse(fs08NineText.contains("UInt8"))
        XCTAssertTrue(fs08NineText.contains("switch _cf_test0"))

        // FS10 非 2 分支回退 FS07
        let fs10Three = collect(ifElseIfSource)[0]
        let fs10Fallback = rewriteText(pattern: .fs10, site: fs10Three, sentinels: ["t0", "t1", "t2"])
        XCTAssertFalse(fs10Fallback.contains("_cf_test0_t1"))
        XCTAssertTrue(fs10Fallback.contains("switch _cf_test0"))

        // FS11 单条件回退 FS01
        let fs11Single = collect(simpleIfSource("ready", body: "ko_work()"))[0]
        let fs11Fallback = rewriteText(pattern: .fs11, site: fs11Single, sentinels: ["p1"])
        XCTAssertTrue(fs11Fallback.contains("var _cf_test0: Int = 0"))
        XCTAssertFalse(fs11Fallback.contains("case 2:"))

        // FS03 使用 String state，禁止局部 enum
        let fs03Site = collect(simpleIfSource("go", body: "ko_run()"))[0]
        let fs03Text = rewriteText(pattern: .fs03, site: fs03Site, sentinels: ["active"], carrierKind: .string)
        XCTAssertTrue(fs03Text.contains("var _cf_test0 = \"\""))
        XCTAssertTrue(fs03Text.contains("case \"active\":"))
        XCTAssertFalse(fs03Text.contains("enum "))

        // GD01 else: return / break / continue
        for fixture in [SiteFixture.guardBoolReturn, .guardBoolBreak, .guardBoolContinue] {
            let src = fixture.source(in: self)
            let site = collect(src)[0]
            XCTAssertNotNil(applyDeterministic(pattern: .gd01, source: src, site: site, sentinels: ["pass", "fail"]))
        }

        // GD02 消费 guard + tail
        let gd02Site = collect(bindingGuardSource)[0]
        let gd02Plan = KoControlFlowPlan(
            site: gd02Site,
            patternID: .gd02,
            flagName: Self.testFlagName,
            sentinels: ["ok"],
            carrierKind: .string
        )
        XCTAssertEqual(KoControlFlowPatternApply.consumedBlockItemCount(plan: gd02Plan), 2)
        let gd02Applied = applyDeterministic(pattern: .gd02, source: bindingGuardSource, site: gd02Site, sentinels: ["ok"])
        XCTAssertNotNil(gd02Applied)
        XCTAssertFalse(gd02Applied!.contains("guard let vc"))
        XCTAssertTrue(gd02Applied!.contains("ko_use(vc)"))

        // SW01 合并 case label
        let swCombined = collect(SiteFixture.switchCombinedLabels.source(in: self))[0]
        let swText = rewriteText(pattern: .sw01, site: swCombined, sentinels: ["s0", "s1", "s2"])
        XCTAssertTrue(swText.contains("name == \"A\" || name == \"B\""))
    }

    /// 所有采集 / eligibility 排除路径：必须不采集或不可 apply。
    func testExhaustiveExclusionPaths() {
        let cfg = KoControlFlowTransformConfig.fallback

        for row in ExclusionCase.allCases {
            let sites = collect(row.source(in: self))
            if row.expectNoCollection {
                XCTAssertTrue(sites.isEmpty, row.id)
                continue
            }
            XCTAssertFalse(sites.isEmpty, row.id)
            let site = sites[0]
            XCTAssertFalse(KoControlFlowEligibility.isEligibleSite(site, config: cfg), row.id)
            for pattern in KoControlFlowPatternID.allCases {
                let transformable = KoControlFlowEligibility.isEligibleSite(site, config: cfg)
                    && KoControlFlowEligibility.pattern(pattern, canApplyTo: site, config: cfg)
                XCTAssertFalse(transformable, "\(row.id) must not transform with \(pattern.rawValue)")
            }
        }

        // depth > 5
        var deepSite = collect(simpleIfSource("a", body: "ko_x()"))[0]
        deepSite = KoControlFlowSite(
            id: deepSite.id,
            filePath: deepSite.filePath,
            methodName: deepSite.methodName,
            returnTypeText: deepSite.returnTypeText,
            construct: deepSite.construct,
            kind: deepSite.kind,
            depth: 6,
            startLine: deepSite.startLine,
            utf8Offset: deepSite.utf8Offset,
            utf8EndOffset: deepSite.utf8EndOffset,
            branches: deepSite.branches,
            conditionCount: deepSite.conditionCount
        )
        XCTAssertFalse(KoControlFlowEligibility.isEligibleSite(deepSite, config: cfg))

        // 内层 if 不单独采集
        let nested = collect(nestedIfSource)
        XCTAssertEqual(nested.count, 1)
        XCTAssertEqual(nested[0].kind, .simpleIf)

        // else-if 链只采根
        XCTAssertEqual(collect(ifElseIfSource).count, 1)
    }

    func testPreservesSwitchCaseBodyIndent() {
        let source = """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                ko_post("path") { res in
                    if res.ko_ok {
                        ko_work()
                    } else {
                        ko_fail()
                    }
                }
            }
        }
        """
        let sites = collect(source)
        XCTAssertEqual(sites.count, 1)
        guard let applied = applyDeterministic(
            pattern: .fs07,
            source: source,
            site: sites[0],
            sentinels: ["s0", "s1"]
        ) else {
            XCTFail("apply failed")
            return
        }
        let lines = applied.components(separatedBy: "\n")
        guard let caseLine = lines.firstIndex(where: { $0.contains("case \"s0\"") }) else {
            XCTFail("missing case line")
            return
        }
        let bodyLine = lines[caseLine + 1]
        let caseIndent = lines[caseLine].prefix(while: { $0 == " " }).count
        let bodyIndent = bodyLine.prefix(while: { $0 == " " }).count
        XCTAssertGreaterThan(
            bodyIndent,
            caseIndent,
            "case body must be indented past case label; case=\(caseIndent) body=\(bodyIndent) line=\(bodyLine)"
        )
    }

    func testPreservesStatementIndentInClosure() {
        let source = """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                ko_post("path") { res in
                    if ready {
                        ko_work()
                    }
                }
            }
        }
        """
        let sites = collect(source)
        XCTAssertEqual(sites.count, 1)
        guard let applied = applyDeterministic(
            pattern: .fs01,
            source: source,
            site: sites[0],
            sentinels: ["p1"]
        ) else {
            XCTFail("apply failed")
            return
        }
        let flagLine = applied.components(separatedBy: "\n").first { $0.contains("var _cf_test0") }
        XCTAssertNotNil(flagLine)
        XCTAssertTrue(
            flagLine?.hasPrefix("            ") == true,
            "expected closure-body indent (12 spaces), got: \(flagLine ?? "")"
        )
    }

    func testBindingScopeExclusions() {
        let cfg = KoControlFlowTransformConfig.fallback

        // if let 绑定在分支体内使用 → 采集阶段即跳过
        let bindLeakSource = simpleIfSource("ok", body: "ko_x()").replacingOccurrences(
            of: "if ok {",
            with: "if let code = ko_code {"
        ).replacingOccurrences(of: "ko_x()", with: "dict[\"code\"] = code")
        XCTAssertTrue(collect(bindLeakSource).isEmpty)

        // if case 模式绑定在分支体内使用 → 搬到 switch case 会泄漏作用域
        let patternBindLeak = """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                let removeSlot = Optional<() -> Void>.none
                if case .some(let fn) = removeSlot {
                    fn()
                }
            }
        }
        """
        XCTAssertTrue(collect(patternBindLeak).isEmpty)

        // if let 绑定仅在后续条件中引用 → FS11 不可 apply
        let pipeLeak = """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                if let v = ko_get("v") as? String, !v.isEmpty {
                    ko_pipe()
                }
            }
        }
        """
        let pipeSites = collect(pipeLeak)
        XCTAssertEqual(pipeSites.count, 1)
        let pipeSite = pipeSites[0]
        XCTAssertTrue(KoControlFlowEligibility.isEligibleSite(pipeSite, config: cfg))
        XCTAssertFalse(KoControlFlowEligibility.pattern(.fs11, canApplyTo: pipeSite, config: cfg))
    }

    /// 采集结构：每种 construct / kind 的字段必须正确。
    func testExhaustiveSiteCollectionShape() {
        struct Expectation {
            let fixture: SiteFixture
            let kind: KoControlFlowSiteKind
            let branchCount: Int
            let minConditionCount: Int?
        }
        let rows: [Expectation] = [
            .init(fixture: .simpleIf, kind: .simpleIf, branchCount: 1, minConditionCount: nil),
            .init(fixture: .ifElse, kind: .ifElse, branchCount: 2, minConditionCount: nil),
            .init(fixture: .ifElseIfChain, kind: .ifElseIfChain, branchCount: 3, minConditionCount: nil),
            .init(fixture: .pipeIf, kind: .simpleIf, branchCount: 1, minConditionCount: 2),
            .init(fixture: .guardBoolReturn, kind: .guardBool, branchCount: 1, minConditionCount: nil),
            .init(fixture: .guardBinding, kind: .guardBinding, branchCount: 1, minConditionCount: nil),
            .init(fixture: .switchTwoCase, kind: .switchStmt, branchCount: 3, minConditionCount: nil),
            .init(fixture: .switchCombinedLabels, kind: .switchStmt, branchCount: 3, minConditionCount: nil),
        ]
        for row in rows {
            let site = row.fixture.pickSite(from: collect(row.fixture.source(in: self)))
            XCTAssertEqual(site.kind, row.kind, row.fixture.rawValue)
            XCTAssertEqual(site.branches.count, row.branchCount, row.fixture.rawValue)
            if let min = row.minConditionCount {
                XCTAssertGreaterThanOrEqual(site.conditionCount, min, row.fixture.rawValue)
            }
        }

        let overrideSite = SiteFixture.overrideSimpleIf.pickSite(
            from: collect(SiteFixture.overrideSimpleIf.source(in: self))
        )
        XCTAssertEqual(overrideSite.methodName, "ko_viewHook")

        let combined = SiteFixture.switchCombinedLabels.pickSite(
            from: collect(SiteFixture.switchCombinedLabels.source(in: self))
        )
        let nonDefault = combined.branches.filter { !$0.isDefaultCase }
        XCTAssertEqual(nonDefault[0].switchLabels, ["A", "B"])
    }

    /// Rewriter 拼接路径：if / guard / switch（含 ExpressionStmt 包裹）与幂等跳过。
    func testExhaustiveRewriterSplicePaths() {
        XCTAssertNotNil(
            applyDeterministic(
                pattern: .fs01,
                source: simpleIfSource("ready", body: "ko_work()"),
                site: collect(simpleIfSource("ready", body: "ko_work()"))[0],
                sentinels: ["p1"]
            )
        )

        // guard splice
        XCTAssertNotNil(applyDeterministic(
            pattern: .gd01,
            source: boolGuardSource,
            site: collect(boolGuardSource)[0],
            sentinels: ["pass", "fail"]
        ))

        // switch splice
        XCTAssertNotNil(applyDeterministic(
            pattern: .sw01,
            source: switchSource,
            site: collect(switchSource)[0],
            sentinels: ["s0", "s1", "s2"]
        ))

        // ExpressionStmt 包裹 if（带 UIKit header 的完整文件）
        let src = simpleIfSource("ready", body: "ko_work()")
        let tree = Parser.parse(source: src)
        let funcDecl = tree.statements.compactMap { stmt -> FunctionDeclSyntax? in
            if let ext = stmt.item.as(ExtensionDeclSyntax.self) {
                return ext.memberBlock.members.first?.decl.as(FunctionDeclSyntax.self)
            }
            if let cls = stmt.item.as(ClassDeclSyntax.self) {
                return cls.memberBlock.members.first?.decl.as(FunctionDeclSyntax.self)
            }
            return nil
        }.first
        guard let funcDecl,
              let item = funcDecl.body?.statements.first,
              case .stmt(let stmt) = item.item
        else {
            XCTFail("missing ExpressionStmt if")
            return
        }
        XCTAssertNotNil(stmt.as(ExpressionStmtSyntax.self)?.expression.as(IfExprSyntax.self))

        // 幂等：二次 apply 不再修改
        let idempotentSrc = simpleIfSource("ready", body: "ko_bar(vc)")
        guard let once = applyDeterministic(
            pattern: .fs01,
            source: idempotentSrc,
            site: collect(idempotentSrc)[0],
            sentinels: ["p1"]
        ) else {
            XCTFail("first apply failed")
            return
        }
        XCTAssertTrue(collect(once).isEmpty)
        let file = makeFile(relativePath: "KoFoo.swift", text: once)
        let stalePlan = KoControlFlowPlan(
            site: collect(idempotentSrc)[0],
            patternID: .fs01,
            flagName: Self.testFlagName,
            sentinels: ["p1"],
            carrierKind: .string
        )
        XCTAssertNil(KoControlFlowApplicator.apply(file: file, plans: [stalePlan]))
    }

    func testControlFlowTransformPassDryRunOnFixture() throws {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("ko-cf-pass-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }

        let fileURL = dir.appendingPathComponent("KoFixture.swift")
        try simpleIfSource("ready", body: "ko_work()").write(to: fileURL, atomically: true, encoding: .utf8)

        let pass = ControlFlowTransformPass(seed: 1, seedLabel: "1", inPlace: false)
        let report = try pass.run(paths: [dir])
        XCTAssertGreaterThan(report.eligibleSites, 0)
        XCTAssertGreaterThan(report.appliedSites, 0)
        XCTAssertEqual(report.modifiedFiles, 1)
        XCTAssertEqual(report.writtenFiles, 0)
    }

    // MARK: - Planner（确定性逻辑，不验证随机选 pattern）

    func testPlannerRejectsIneligibleSite() {
        var site = collect(simpleIfSource("a", body: "ko_x()"))[0]
        site = KoControlFlowSite(
            id: site.id,
            filePath: site.filePath,
            methodName: site.methodName,
            returnTypeText: site.returnTypeText,
            construct: site.construct,
            kind: site.kind,
            depth: 6,
            startLine: site.startLine,
            utf8Offset: site.utf8Offset,
            utf8EndOffset: site.utf8EndOffset,
            branches: site.branches,
            conditionCount: site.conditionCount
        )
        var planner = KoControlFlowPlanner(seed: 1)
        XCTAssertTrue(planner.buildPlans(from: [site]).plans.isEmpty)
    }

    func testPlannerSkipsOverlappingSites() {
        let src = """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_overlap() {
                guard let x = ko_get("k") as? String else {
                    return
                }
                if x == "a" {
                    ko_a()
                }
            }
        }
        """
        let sites = collect(src)
        XCTAssertEqual(sites.count, 2)
        var planner = KoControlFlowPlanner(seed: 99)
        let result = planner.buildPlans(from: sites)
        XCTAssertLessThanOrEqual(Set(result.plans.map(\.site.id)).count, 1)
    }

    func testRewriteValidatesParse() {
        let site = collect(simpleIfSource("ok", body: "ko_x()"))[0]
        let badPlan = KoControlFlowPlan(
            site: site,
            patternID: .fs01,
            flagName: "bad_flag",
            sentinels: ["p1"],
            carrierKind: .string
        )
        XCTAssertNil(KoControlFlowPatternApply.rewrite(plan: badPlan))
    }

    func testGD01PreservesTailOutside() {
        let applied = applyDeterministic(
            pattern: .gd01,
            source: boolGuardSource,
            site: collect(boolGuardSource)[0],
            sentinels: ["pass", "fail"]
        )
        XCTAssertNotNil(applied)
        XCTAssertTrue(applied!.contains("ko_after()"))
        let lines = applied!.components(separatedBy: "\n").map { $0.trimmingCharacters(in: .whitespaces) }
        let switchIdx = lines.firstIndex(where: { $0.hasPrefix("switch _cf_test0") })
        let afterIdx = lines.firstIndex(where: { $0.contains("ko_after()") })
        XCTAssertNotNil(switchIdx)
        XCTAssertNotNil(afterIdx)
        if let switchIdx, let afterIdx {
            XCTAssertGreaterThan(afterIdx, switchIdx)
        }
    }

    func testGD03PreservesTailAfterGuard() {
        let source = """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_activateHost(_ vc: UIViewController) {
                guard let scene = ko_getHost(vc, "scene") as? String else {
                    return
                }
                guard ko_getHost(vc, "bound") == nil else {
                    return
                }
                ko_setHost(vc, "bound", scene)
                ko_installContent(vc)
                if scene == "login" {
                    ko_loginBind(vc)
                } else if scene == "web" {
                    ko_webBind(vc)
                } else if scene == "simpleWeb" {
                    ko_simpleWebBind(vc)
                }
            }
        }
        """
        let sites = collect(source)
        let boundGuard = sites.first { $0.kind == .guardBool && ($0.branches.first?.conditionText?.contains("bound") == true) }
        XCTAssertNotNil(boundGuard)
        guard let site = boundGuard else { return }

        let applied = applyDeterministic(
            pattern: .gd03,
            source: source,
            site: site,
            sentinels: ["pass", "fail"],
            carrierKind: .string
        )
        XCTAssertNotNil(applied)
        XCTAssertFalse(applied!.contains("guard ko_getHost(vc, \"bound\") == nil else"))
        XCTAssertTrue(applied!.contains("ko_setHost(vc, \"bound\", scene)"))
        XCTAssertTrue(applied!.contains("ko_installContent(vc)"))
        XCTAssertTrue(applied!.contains("ko_loginBind(vc)"))
        XCTAssertTrue(applied!.contains("ko_webBind(vc)"))
        XCTAssertTrue(applied!.contains("ko_simpleWebBind(vc)"))
        XCTAssertFalse(Parser.parse(source: applied!).hasError)
    }

    func testSemanticFS12DoesNotUseDefer() {
        let source = """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                if ready {
                    ko_first()
                }
                ko_second()
            }
        }
        """
        let site = collect(source)[0]
        let text = rewriteText(pattern: .fs12, site: site, sentinels: ["p1"])
        XCTAssertFalse(text.contains("defer {"))
        XCTAssertTrue(text.contains("switch _cf_test0"))
    }

    func testSemanticFS19DoesNotUseDefer() {
        let full = """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                if ready {
                    ko_first()
                }
                ko_second()
            }
        }
        """
        let site = collect(full)[0]
        let text = rewriteText(pattern: .fs19, site: site, sentinels: ["p1"])
        XCTAssertFalse(text.contains("defer {"))
        XCTAssertTrue(text.contains("if _cf_test0"))
    }

    func testSemanticBoolCarrierRejectedForMultiBranch() {
        let site = collect(twoBranchIfSource)[0]
        XCTAssertEqual(site.branches.count, 2)
        let kinds = KoControlFlowCarrierRegistry.eligible(for: .fs07, site: site)
        XCTAssertFalse(kinds.contains(.bool))
        let kinds17 = KoControlFlowCarrierRegistry.eligible(for: .fs17, site: site)
        XCTAssertFalse(kinds17.contains(.bool))
    }

    func testSemanticGD04EquivalentToGuard() {
        let source = bindingGuardSource
        let site = collect(source)[0]
        let applied = applyDeterministic(pattern: .gd04, source: source, site: site, sentinels: ["ok"])
        XCTAssertNotNil(applied)
        XCTAssertTrue(applied!.contains("if let vc"))
        XCTAssertTrue(applied!.contains("ko_use(vc)"))
        XCTAssertTrue(applied!.contains("} else {"))
        XCTAssertFalse(applied!.contains("guard let vc"))
    }

    // MARK: - Fixtures & helpers

    private enum SiteFixture: String, CaseIterable {
        case simpleIf
        case ifElse
        case ifElseIfChain
        case pipeIf
        case guardBoolReturn
        case guardBoolBreak
        case guardBoolContinue
        case guardBinding
        case switchTwoCase
        case switchCombinedLabels
        case overrideSimpleIf

        var applicablePatterns: Set<KoControlFlowPatternID> {
            switch self {
            case .simpleIf:
                [.fs01, .fs02, .fs03, .fs04, .fs05, .fs06, .fs12, .fs13, .fs14, .fs15, .fs18, .fs19]
            case .ifElse:
                [.fs02, .fs07, .fs08, .fs09, .fs10, .fs16, .fs17]
            case .ifElseIfChain:
                [.fs07, .fs08, .fs09, .fs16, .fs17]
            case .pipeIf:
                [.fs01, .fs02, .fs03, .fs04, .fs05, .fs06, .fs11, .fs12, .fs13, .fs14, .fs15, .fs18, .fs19]
            case .guardBoolReturn, .guardBoolBreak, .guardBoolContinue:
                [.gd01, .gd03, .gd04]
            case .guardBinding:
                [.gd02, .gd04]
            case .switchTwoCase, .switchCombinedLabels:
                [.sw01, .sw02]
            case .overrideSimpleIf:
                [.fs01, .fs02, .fs03, .fs04, .fs05, .fs06, .fs12, .fs13, .fs14, .fs15, .fs18, .fs19]
            }
        }

        func source(in test: ControlFlowTransformTests) -> String {
            switch self {
            case .simpleIf:
                return test.simpleIfSource("ready", body: "ko_work()")
            case .ifElse:
                return test.twoBranchIfSource
            case .ifElseIfChain:
                return test.ifElseIfSource
            case .pipeIf:
                return test.pipeIfSource
            case .guardBoolReturn:
                return test.boolGuardSource
            case .guardBoolBreak:
                return """
                \(test.kernelFileHeader())
                extension KoKernel {
                    func ko_loop() {
                        while running {
                            guard ok else {
                                break
                            }
                            ko_step()
                        }
                    }
                }
                """
            case .guardBoolContinue:
                return """
                \(test.kernelFileHeader())
                extension KoKernel {
                    func ko_loop() {
                        while running {
                            guard ok else {
                                continue
                            }
                            ko_step()
                        }
                    }
                }
                """
            case .guardBinding:
                return test.bindingGuardSource
            case .switchTwoCase:
                return test.switchSource
            case .switchCombinedLabels:
                return """
                \(test.kernelFileHeader())
                extension KoKernel {
                    func ko_dispatch(_ name: String) {
                        switch name {
                        case "A", "B":
                            ko_ab()
                        case "C":
                            ko_c()
                        default:
                            break
                        }
                    }
                }
                """
            case .overrideSimpleIf:
                return """
                \(test.kernelFileHeader())
                class VC: UIViewController {
                    override func ko_viewHook() {
                        if ready { ko_work() }
                    }
                }
                """
            }
        }

        func pickSite(from sites: [KoControlFlowSite]) -> KoControlFlowSite {
            switch self {
            case .overrideSimpleIf:
                return sites.first { $0.methodName == "ko_viewHook" } ?? sites[0]
            default:
                return sites[0]
            }
        }
    }

    private enum ExclusionCase: String, CaseIterable {
        case transformedIf
        case switchIfDirective
        case switchUnknownDefault
        case nonKoMethod
        case koObjcMethod
        case koSplit
        case availabilityCondition
        case weakSelfCondition
        case dispatchQueueInBranch
        case taskInBranch
        case switchFallthrough
        case switchWhereClause
        case switchNonLiteralCase

        var expectNoCollection: Bool {
            switch self {
            case .transformedIf, .switchIfDirective, .switchUnknownDefault,
                 .nonKoMethod, .koObjcMethod, .switchFallthrough, .switchWhereClause, .switchNonLiteralCase:
                return true
            default:
                return false
            }
        }

        func source(in test: ControlFlowTransformTests) -> String {
            let h = test.kernelFileHeader()
            switch self {
            case .transformedIf:
                return """
                \(h)
                extension KoKernel {
                    func ko_foo() {
                        var _cf_flag0 = ""
                        if ready { _cf_flag0 = "p1" }
                        switch _cf_flag0 {
                        case "p1":
                            work()
                        default:
                            break
                        }
                    }
                }
                """
            case .switchIfDirective:
                return """
                \(h)
                extension KoKernel {
                    func ko_dispatch(_ name: String) {
                        switch name {
                        case "A":
                            ko_a()
                        #if DEBUG
                        case "Dbg":
                            ko_dbg()
                        #endif
                        default:
                            break
                        }
                    }
                }
                """
            case .switchUnknownDefault:
                return """
                \(h)
                extension KoKernel {
                    func ko_dispatch(_ x: Int) {
                        switch x {
                        case 1:
                            ko_one()
                        @unknown default:
                            break
                        }
                    }
                }
                """
            case .nonKoMethod:
                return """
                \(h)
                extension KoKernel {
                    func helper() {
                        if true { ko_work() }
                    }
                }
                """
            case .koObjcMethod:
                return """
                \(h)
                extension KoKernel {
                    func ko_objc_hook() {
                        if true { ko_work() }
                    }
                }
                """
            case .koSplit:
                return """
                \(h)
                extension KoKernel {
                    func ko_split() {
                        if ok {
                            ko_work("ko-split:start")
                        }
                    }
                }
                """
            case .availabilityCondition:
                return test.simpleIfSource("#available(iOS 15, *)", body: "ko_new()")
            case .weakSelfCondition:
                return test.simpleIfSource("[weak self] != nil", body: "ko_weak()")
            case .dispatchQueueInBranch:
                return test.simpleIfSource("ready", body: "DispatchQueue.main.async { ko_work() }")
            case .taskInBranch:
                return test.simpleIfSource("ready", body: "Task { await ko_work() }")
            case .switchFallthrough:
                return """
                \(h)
                extension KoKernel {
                    func ko_sw(_ x: Int) {
                        switch x {
                        case 1:
                            ko_one()
                            fallthrough
                        case 2:
                            ko_two()
                        default:
                            break
                        }
                    }
                }
                """
            case .switchWhereClause:
                return """
                \(h)
                extension KoKernel {
                    func ko_sw(_ x: Int) {
                        switch x {
                        case 1 where x > 0:
                            ko_one()
                        case 2:
                            ko_two()
                        default:
                            break
                        }
                    }
                }
                """
            case .switchNonLiteralCase:
                return """
                \(h)
                extension KoKernel {
                    func ko_sw(_ x: Int) {
                        switch x {
                        case someVar:
                            ko_one()
                        case 2:
                            ko_two()
                        default:
                            break
                        }
                    }
                }
                """
            }
        }

        var id: String { rawValue }
    }

    private static let testFlagName = "_cf_test0"

    private static func testCarrierKind(
        for pattern: KoControlFlowPatternID,
        site: KoControlFlowSite,
        override: KoControlFlowCarrierKind? = nil
    ) -> KoControlFlowCarrierKind {
        if let override { return override }
        return KoControlFlowCarrierRegistry.eligible(for: pattern, site: site).first ?? .string
    }

    private static func sentinels(for pattern: KoControlFlowPatternID, site: KoControlFlowSite) -> [String] {
        let count = KoControlFlowPatternApply.sentinelCount(pattern: pattern, site: site)
        if pattern == .gd01 || pattern == .gd03 { return ["pass", "fail"] }
        return (0..<count).map { "s\($0)" }
    }

    private func rewriteText(
        pattern: KoControlFlowPatternID,
        site: KoControlFlowSite,
        sentinels: [String],
        carrierKind: KoControlFlowCarrierKind? = nil
    ) -> String {
        let plan = KoControlFlowPlan(
            site: site,
            patternID: pattern,
            flagName: Self.testFlagName,
            sentinels: sentinels,
            carrierKind: Self.testCarrierKind(for: pattern, site: site, override: carrierKind)
        )
        return KoControlFlowPatternApply.rewrite(plan: plan)!.trimmedDescription
    }

    @discardableResult
    private func applyDeterministic(
        pattern: KoControlFlowPatternID,
        source: String,
        site: KoControlFlowSite,
        sentinels: [String],
        relativePath: String = "KoTest.swift",
        carrierKind: KoControlFlowCarrierKind? = nil
    ) -> String? {
        let file = makeFile(relativePath: relativePath, text: source)
        let plan = KoControlFlowPlan(
            site: site,
            patternID: pattern,
            flagName: Self.testFlagName,
            sentinels: sentinels,
            carrierKind: Self.testCarrierKind(for: pattern, site: site, override: carrierKind)
        )
        guard KoControlFlowPatternApply.rewrite(plan: plan) != nil else { return nil }
        return KoControlFlowApplicator.apply(file: file, plans: [plan])
    }

    private func collect(_ source: String, relativePath: String = "KoTest.swift") -> [KoControlFlowSite] {
        KoControlFlowSiteCollector.collect(from: makeFile(relativePath: relativePath, text: source))
    }

    private func makeFile(relativePath: String, text: String) -> KoSourceFile {
        KoSourceFile(
            url: URL(fileURLWithPath: "/tmp/\(relativePath)"),
            relativePath: relativePath,
            text: text
        )
    }

    private func kernelFileHeader() -> String {
        """
        import UIKit
        class KoKernel {}
        """
    }

    private func simpleIfSource(_ cond: String, body: String) -> String {
        """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                if \(cond) {
                    \(body)
                }
            }
        }
        """
    }

    private func ifElseSource(_ cond: String, then: String, elseBody: String) -> String {
        """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                if \(cond) {
                    \(then)
                } else {
                    \(elseBody)
                }
            }
        }
        """
    }

    private var twoBranchIfSource: String {
        ifElseSource("mode == \"a\"", then: "ko_a()", elseBody: "ko_b()")
    }

    private var ifElseIfSource: String {
        """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                if scene == "login" {
                    ko_login()
                } else if scene == "web" {
                    ko_web()
                } else {
                    ko_simple()
                }
            }
        }
        """
    }

    private var nineBranchIfSource: String {
        """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                if v == 0 {
                    ko_b0()
                } else if v == 1 {
                    ko_b1()
                } else if v == 2 {
                    ko_b2()
                } else if v == 3 {
                    ko_b3()
                } else if v == 4 {
                    ko_b4()
                } else if v == 5 {
                    ko_b5()
                } else if v == 6 {
                    ko_b6()
                } else if v == 7 {
                    ko_b7()
                } else {
                    ko_b8()
                }
            }
        }
        """
    }

    private var nestedIfSource: String {
        """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_nested() {
                if outer {
                    if inner {
                        ko_deep()
                    }
                }
            }
        }
        """
    }

    private var pipeIfSource: String {
        """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                if ready, ko_hasValue() {
                    ko_pipe()
                }
            }
        }
        """
    }

    private var boolGuardSource: String {
        """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                guard ko_flag else {
                    return
                }
                ko_after()
            }
        }
        """
    }

    private var bindingGuardSource: String {
        """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test() {
                guard let vc = ko_get("webVc") as? UIViewController else {
                    return
                }
                ko_use(vc)
            }
        }
        """
    }

    private var switchSource: String {
        """
        \(kernelFileHeader())
        extension KoKernel {
            func ko_test(_ name: String) {
                switch name {
                case "A":
                    ko_a()
                case "B":
                    ko_b()
                default:
                    break
                }
            }
        }
        """
    }
}
