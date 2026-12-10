import SwiftParser
import SwiftSyntax
import XCTest
@testable import KoAst

enum CallChainTestSupport {
  static func method(
    _ name: String,
    file: String = "KoUnit.swift",
    extendedType: String? = "KoKernel",
    isStatic: Bool = false,
    body: [String]
  ) -> KoCallChainCollectedMethod {
    var items: [KoCallChainBodyItem] = []
    for (index, line) in body.enumerated() {
      let trimmed = line.trimmingCharacters(in: .whitespacesAndNewlines)
      let isEligible = trimmed.hasSuffix("()")
        && trimmed.split(separator: "(").first.map(String.init)?.hasPrefix("ko_") == true
        && !trimmed.contains("return")
      items.append(
        KoCallChainBodyItem(index: index, sourceText: trimmed, isEligibleVoidKoCall: isEligible)
      )
    }
    return KoCallChainCollectedMethod(
      name: name,
      file: file,
      extendedType: extendedType,
      isStatic: isStatic,
      hasObjcAttribute: false,
      isOverride: false,
      bodyItems: items
    )
  }

  static func apply(
    source: String,
    plans: [KoCallChainPlan],
    fileName: String = "KoUnit.swift"
  ) -> String {
    KoCallChainDeclRewriter.rewrite(source: source, plans: plans, fileName: fileName) ?? source
  }
}

final class CallChainEligibilityTests: XCTestCase {
  func testEligibleWhenTwoConsecutiveKoCalls() {
    let method = CallChainTestSupport.method(
      "ko_loginRootViewController",
      body: ["ko_configHUD()", "ko_bootstrap()", "ko_ordersLoad()", "return ko_makeNavigation(root: ko_makeLoginHost())"]
    )
    XCTAssertTrue(KoCallChainEligibility.isEligibleParent(method))
  }

  func testRejectsSingleKoCall() {
    let method = CallChainTestSupport.method("ko_onlyOne", body: ["ko_flag(\"x\")"])
    XCTAssertFalse(KoCallChainEligibility.isEligibleParent(method))
  }

  func testRejectsTrailingClosureCall() {
    let source = """
    class KoKernel {
        func ko_loginPerformAuto() {
            ko_showLoading()
            ko_autoLogin { [weak self] data in
                self?.ko_loginHandleResponse(data, isAuto: true)
            }
        }
    }
    """
    let tree = Parser.parse(source: source)
    let method = KoCallChainMethodCollector(file: "KoUnit.swift").collect(tree: tree).first!
    XCTAssertTrue(method.bodyItems[0].isEligibleVoidKoCall)
    XCTAssertFalse(method.bodyItems[1].isEligibleVoidKoCall)
    XCTAssertFalse(KoCallChainEligibility.isEligibleParent(method))
  }
}

final class CallChainPlannerTests: XCTestCase {
  func testAllEligibleBodyLeavesAtLeastOneStatement() {
    let method = CallChainTestSupport.method(
      "ko_prepareAll",
      body: ["ko_a()", "ko_b()", "ko_c()"]
    )
    let config = KoCallChainTransformConfig(minSelectPercent: 100, maxSelectPercent: 100, minChainLength: 2)
    let planner = KoCallChainPlanner(seed: 1, config: config, reservedMethodNames: ["ko_prepareAll"])
    let result = planner.build(from: [method])
    XCTAssertEqual(result.plans.count, 1)
    guard let plan = result.plans.first else {
      return XCTFail("missing plan")
    }
    XCTAssertEqual(plan.statementRange.count, 2)
    XCTAssertEqual(plan.extractedStatements, ["ko_a()", "ko_b()"])
  }

  func testMixedBodyCanExtractFullRun() {
    let method = CallChainTestSupport.method(
      "ko_loginRootViewController",
      body: ["ko_configHUD()", "ko_bootstrap()", "ko_ordersLoad()", "return ko_makeNavigation(root: ko_makeLoginHost())"]
    )
    let config = KoCallChainTransformConfig(minSelectPercent: 100, maxSelectPercent: 100, minChainLength: 2)
    let planner = KoCallChainPlanner(seed: 42, config: config, reservedMethodNames: ["ko_loginRootViewController"])
    let result = planner.build(from: [method])
    XCTAssertEqual(result.plans.count, 1)
    guard let plan = result.plans.first else {
      return XCTFail("missing plan")
    }
    XCTAssertGreaterThanOrEqual(plan.statementRange.count, 2)
    XCTAssertLessThanOrEqual(plan.statementRange.count, 3)
  }
}

final class CallChainDeclRewriterTests: XCTestCase {
  func testRewritesLoginRootViewControllerExample() {
    let source = """
    import UIKit
    class KoLoginSetup {
        func ko_loginRootViewController() -> UIViewController {
            ko_configHUD()
            ko_bootstrap()
            ko_ordersLoad()
            return ko_makeNavigation(root: ko_makeLoginHost())
        }
    }
    """
    let plan = KoCallChainPlan(
      file: "KoUnit.swift",
      extendedType: "KoLoginSetup",
      isStatic: false,
      parentMethodName: "ko_loginRootViewController",
      helperMethodName: "ko_loginRootViewControllerSeq",
      statementRange: 0..<2,
      extractedStatements: ["ko_configHUD()", "ko_bootstrap()"]
    )
    let updated = CallChainTestSupport.apply(source: source, plans: [plan])
    XCTAssertTrue(updated.contains("ko_loginRootViewControllerSeq()"))
    XCTAssertFalse(updated.contains("\nko_loginRootViewControllerSeq()"))
    XCTAssertTrue(updated.range(of: #"\n[ ]+ko_loginRootViewControllerSeq\(\)"#, options: .regularExpression) != nil)
    XCTAssertFalse(updated.contains("\n\n\n    func ko_loginRootViewControllerSeq()"))
    XCTAssertFalse(updated.contains("}func "))
  }

  func testPreservesClosureBodyIndentation() {
    let source = """
    class KoKernel {
        func ko_loginPerformAuto() {
            ko_showLoading()
            ko_autoLogin { [weak self] data in
                self?.ko_loginHandleResponse(data, isAuto: true)
            }
        }
    }
    """
    let plan = KoCallChainPlan(
      file: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      parentMethodName: "ko_loginPerformAuto",
      helperMethodName: "ko_loginPerformAutoSeq",
      statementRange: 0..<2,
      extractedStatements: [
        "        ko_showLoading()",
        "        ko_autoLogin { [weak self] data in\n            self?.ko_loginHandleResponse(data, isAuto: true)\n        }",
      ]
    )
    let updated = CallChainTestSupport.apply(source: source, plans: [plan])
    XCTAssertTrue(updated.contains("self?.ko_loginHandleResponse(data, isAuto: true)"))
    XCTAssertTrue(updated.contains("\n            self?.ko_loginHandleResponse(data, isAuto: true)"))
    XCTAssertFalse(updated.contains("\n        self?.ko_loginHandleResponse(data, isAuto: true)"))
    XCTAssertFalse(updated.contains("\n\n\n    func ko_loginPerformAutoSeq()"))
    XCTAssertFalse(updated.contains("}func "))
  }

  func testCollectsEligibleCallsFromSyntaxTree() {
    let source = """
    class KoKernel {
        func ko_demo() {
            ko_a()
            ko_b()
            ko_c()
        }
    }
    """
    let tree = Parser.parse(source: source)
    let methods = KoCallChainMethodCollector(file: "KoUnit.swift").collect(tree: tree)
    XCTAssertEqual(methods.count, 1)
    guard let method = methods.first else {
      return XCTFail("missing method")
    }
    XCTAssertEqual(method.bodyItems.filter(\.isEligibleVoidKoCall).count, 3)
    XCTAssertTrue(KoCallChainEligibility.isEligibleParent(method))
  }
}

final class CallChainSemanticValidatorTests: XCTestCase {
  func testPreservesAllStatementsAndHelperCallPosition() throws {
    let source = """
    class KoKernel {
        func ko_loginRootViewController() -> UIViewController {
            ko_configHUD()
            ko_bootstrap()
            ko_ordersLoad()
            return ko_makeNavigation(root: ko_makeLoginHost())
        }
    }
    """
    let plan = KoCallChainPlan(
      file: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      parentMethodName: "ko_loginRootViewController",
      helperMethodName: "ko_loginRootViewControllerSeq",
      statementRange: 1..<3,
      extractedStatements: ["ko_bootstrap()", "ko_ordersLoad()"]
    )
    let rewritten = CallChainTestSupport.apply(source: source, plans: [plan])
    try KoCallChainSemanticValidator.validate(
      originalSources: ["KoUnit.swift": source],
      fileTexts: ["KoUnit.swift": rewritten],
      plans: [plan]
    )
  }

  func testMiddleExtractionKeepsPrefixAndSuffix() throws {
    let source = """
    class KoKernel {
        func ko_bootstrap() {
            ko_bootstrapMeta()
            ko_bootstrapPaths()
            ko_bootstrapUrls()
            ko_bootstrapLinks()
            ko_bootstrapDevice()
            ko_set("webMessageHandlers", "x")
        }
    }
    """
    let plan = KoCallChainPlan(
      file: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      parentMethodName: "ko_bootstrap",
      helperMethodName: "ko_bootstrapSeq",
      statementRange: 2..<4,
      extractedStatements: ["ko_bootstrapUrls()", "ko_bootstrapLinks()"]
    )
    let rewritten = CallChainTestSupport.apply(source: source, plans: [plan])
    try KoCallChainSemanticValidator.validate(
      originalSources: ["KoUnit.swift": source],
      fileTexts: ["KoUnit.swift": rewritten],
      plans: [plan]
    )
    XCTAssertTrue(rewritten.contains("ko_bootstrapMeta()"))
    XCTAssertTrue(rewritten.contains("ko_bootstrapPaths()"))
    XCTAssertTrue(rewritten.contains("ko_bootstrapDevice()"))
    XCTAssertTrue(rewritten.contains("ko_set(\"webMessageHandlers\", \"x\")"))
  }

  func testEndToEndPassValidatesCoreLikeSource() throws {
    let source = """
    extension KoKernel {
        func ko_chainHost() -> Int {
            ko_one()
            ko_two()
            ko_three()
            return 1
        }
        func ko_one() {}
        func ko_two() {}
        func ko_three() {}
    }
    """
    let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    defer { try? FileManager.default.removeItem(at: dir) }
    let fileURL = dir.appendingPathComponent("KoTmp.swift")
    try source.write(to: fileURL, atomically: true, encoding: .utf8)

    let config = KoCallChainTransformConfig(minSelectPercent: 100, maxSelectPercent: 100, minChainLength: 2)
    let pass = CallChainTransformPass(seed: 7, seedLabel: "7", inPlace: true, config: config)
    _ = try pass.run(paths: [dir])
  }
}

final class CallChainTransformPassTests: XCTestCase {
  func testRunRewritesFileInPlace() throws {
    let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    defer { try? FileManager.default.removeItem(at: dir) }

    let fileURL = dir.appendingPathComponent("KoTmp.swift")
    let source = """
    class KoTmp {
        func ko_chainHost() -> Int {
            ko_one()
            ko_two()
            ko_three()
            return 1
        }
        func ko_one() {}
        func ko_two() {}
        func ko_three() {}
    }
    """
    try source.write(to: fileURL, atomically: true, encoding: .utf8)

    let config = KoCallChainTransformConfig(minSelectPercent: 100, maxSelectPercent: 100, minChainLength: 2)
    let pass = CallChainTransformPass(seed: 7, seedLabel: "7", inPlace: true, config: config)
    let report = try pass.run(paths: [dir])
    XCTAssertGreaterThan(report.extractedChains, 0)

    let updated = try String(contentsOf: fileURL, encoding: .utf8)
    XCTAssertTrue(updated.contains("Seq"))
  }
}
