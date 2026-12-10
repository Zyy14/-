import SwiftParser
import SwiftSyntax
import XCTest
@testable import KoAst

enum VoidMergeTestSupport {
  static func method(
    _ name: String,
    file: String = "KoUnit.swift",
    extendedType: String? = "KoKernel",
    isStatic: Bool = false,
    body: [String] = ["ko_flag(\"x\")"]
  ) -> KoVoidMergeCollectedMethod {
    KoVoidMergeCollectedMethod(
      name: name,
      file: file,
      extendedType: extendedType,
      isStatic: isStatic,
      hasObjcAttribute: false,
      isOverride: false,
      availabilityAttributes: [],
      bodyStatements: body
    )
  }

  static func branch(
    _ name: String,
    file: String = "KoUnit.swift",
    literal: String,
    body: [String]
  ) -> KoVoidMergeBranch {
    KoVoidMergeBranch(
      originalMethodName: name,
      sourceFile: file,
      discriminatorLiteral: literal,
      compareLiteral: literal,
      bodyStatements: body
    )
  }

  static func applyAll(
    sources: [String: String],
    plans: [KoVoidMergePlan]
  ) -> [String: String] {
    var texts = sources
    let catalog = KoVoidMergePlanCatalog.build(plans: plans)
    for (fileName, source) in sources {
      var text = source
      if let updated = KoVoidMergeDeclRewriter.rewrite(source: text, plans: plans, fileName: fileName) {
        text = updated
      }
      if let updated = KoVoidMergeCallRewriter.rewrite(source: text, catalog: catalog, fileName: fileName) {
        text = updated
      }
      texts[fileName] = text
    }
    return texts
  }

  static func apply(
    source: String,
    plans: [KoVoidMergePlan],
    fileName: String = "KoUnit.swift"
  ) -> String {
    var text = source
    if let updated = KoVoidMergeDeclRewriter.rewrite(source: text, plans: plans, fileName: fileName) {
      text = updated
    }
    let catalog = KoVoidMergePlanCatalog.build(plans: plans)
    if let updated = KoVoidMergeCallRewriter.rewrite(source: text, catalog: catalog, fileName: fileName) {
      text = updated
    }
    return text
  }
}

final class VoidMergeEligibilityTests: XCTestCase {
  func testRejectsParametricMethod() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_withArg(_ x: Int) {}
    }
    """
    let tree = Parser.parse(source: source)
    let methods = KoVoidMergeMethodCollector(file: "KoUnit.swift", source: source).collect(tree: tree)
    XCTAssertTrue(methods.isEmpty)
  }

  func testCollectsVoidNoArgKoMethod() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_alpha() { ko_flag("a") }
    }
    """
    let tree = Parser.parse(source: source)
    let methods = KoVoidMergeMethodCollector(file: "KoUnit.swift", source: source).collect(tree: tree)
    XCTAssertEqual(methods.count, 1)
    XCTAssertEqual(methods[0].name, "ko_alpha")
    XCTAssertTrue(methods[0].bodyStatements.contains("ko_flag(\"a\")"))
  }
}

final class VoidMergePlannerTests: XCTestCase {
  func testPicksAtLeastTwentyPercent() {
    var methods: [KoVoidMergeCollectedMethod] = []
    for index in 0..<20 {
      methods.append(VoidMergeTestSupport.method("ko_void\(index)"))
    }
    let config = KoVoidMergeTransformConfig(minSelectPercent: 20, maxSelectPercent: 80, maxBranchesPerMethod: 3)
    let result = KoVoidMergePlanner(seed: 7, config: config).build(from: methods)
    XCTAssertEqual(result.eligibleTotal, 20)
    XCTAssertGreaterThanOrEqual(result.pickedTotal, 4)
    XCTAssertLessThanOrEqual(result.pickedTotal, 16)
  }

  func testMergedMethodHasAtMostThreeBranches() {
    var methods: [KoVoidMergeCollectedMethod] = []
    for index in 0..<30 {
      methods.append(VoidMergeTestSupport.method("ko_m\(index)"))
    }
    let result = KoVoidMergePlanner(seed: 99, config: .fallback).build(from: methods)
    for plan in result.plans {
      XCTAssertGreaterThanOrEqual(plan.branches.count, 2)
      XCTAssertLessThanOrEqual(plan.branches.count, 3)
    }
  }
}

final class VoidMergeTransformTests: XCTestCase {
  func testMergesMethodsAndRewritesCalls() {
    let plan = KoVoidMergePlan(
      insertFile: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeRoute",
      paramName: "channel",
      paramTypeText: "String",
      branches: [
        VoidMergeTestSupport.branch("ko_alpha", literal: "\"A1\"", body: ["ko_flag(\"a\")"]),
        VoidMergeTestSupport.branch("ko_beta", literal: "\"B2\"", body: ["ko_flag(\"b\")"]),
      ]
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_alpha() {
            ko_flag("a")
        }
        func ko_beta() {
            ko_flag("b")
        }
        func ko_use() {
            ko_alpha()
            ko_beta()
        }
    }
    """
    let out = VoidMergeTestSupport.apply(source: source, plans: [plan])
    XCTAssertFalse(out.contains("func ko_alpha()"))
    XCTAssertFalse(out.contains("func ko_beta()"))
    XCTAssertTrue(out.contains("func ko_mergeRoute(_ channel: String)"))
    XCTAssertTrue(out.contains("if channel == \"A1\""))
    XCTAssertTrue(out.contains("} else if channel == \"B2\""))
    XCTAssertTrue(out.contains("ko_mergeRoute(\"A1\")"))
    XCTAssertTrue(out.contains("ko_mergeRoute(\"B2\")"))
  }

  func testCallRewritePreservesStatementNewlines() {
    let plan = KoVoidMergePlan(
      insertFile: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeRoute",
      paramName: "channel",
      paramTypeText: "String",
      branches: [
        VoidMergeTestSupport.branch("ko_alpha", literal: "\"A1\"", body: ["ko_flag(\"a\")"]),
        VoidMergeTestSupport.branch("ko_beta", literal: "\"B2\"", body: ["ko_flag(\"b\")"]),
      ]
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_alpha() { ko_flag("a") }
        func ko_beta() { ko_flag("b") }
        func ko_use() {
            if ko_flag("x") {
                ko_alpha()
            }
            ko_beta()
        }
    }
    """
    let out = VoidMergeTestSupport.apply(source: source, plans: [plan])
    XCTAssertFalse(out.contains("{ko_mergeRoute"))
    XCTAssertFalse(out.contains("}ko_mergeRoute"))
    XCTAssertTrue(out.contains("ko_mergeRoute(\"A1\")"))
    XCTAssertFalse(out.contains("}ko_mergeRoute"))
  }

  func testCodegenSwitchDispatch() {
    let plan = KoVoidMergePlan(
      insertFile: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeRoute",
      paramName: "channel",
      paramTypeText: "String",
      dispatchStyle: .switchExpr,
      branches: [
        VoidMergeTestSupport.branch("ko_alpha", literal: "\"A1\"", body: ["ko_flag(\"a\")"]),
        VoidMergeTestSupport.branch("ko_beta", literal: "\"B2\"", body: ["ko_flag(\"b\")"]),
      ]
    )
    let rendered = KoVoidMergeCodeGen.renderMethod(plan)
    XCTAssertTrue(rendered.contains("switch channel {"))
    XCTAssertTrue(rendered.contains("case \"A1\":"))
    XCTAssertTrue(rendered.contains("case \"B2\":"))
    XCTAssertTrue(rendered.contains("default:"))
    XCTAssertTrue(rendered.contains("break"))
    XCTAssertFalse(rendered.contains("else if"))
  }

  func testPlannerRandomlyPicksIfOrSwitchDispatch() {
    var methods: [KoVoidMergeCollectedMethod] = []
    for index in 0..<24 {
      methods.append(VoidMergeTestSupport.method("ko_dispatch\(index)"))
    }
    let config = KoVoidMergeTransformConfig(minSelectPercent: 100, maxSelectPercent: 100, maxBranchesPerMethod: 3)
    var ifCount = 0
    var switchCount = 0
    for seed in 0..<64 {
      let result = KoVoidMergePlanner(seed: UInt64(seed), config: config).build(from: methods)
      for plan in result.plans {
        switch plan.dispatchStyle {
        case .ifElse: ifCount += 1
        case .switchExpr: switchCount += 1
        }
      }
    }
    XCTAssertGreaterThan(ifCount, 0)
    XCTAssertGreaterThan(switchCount, 0)
  }

  func testCodegenUsesWordBankParamNameAndBasicType() {
    var methods = [
      VoidMergeTestSupport.method("ko_one", body: ["ko_flag(\"1\")"]),
      VoidMergeTestSupport.method("ko_two", body: ["ko_flag(\"2\")"]),
      VoidMergeTestSupport.method("ko_three", body: ["ko_flag(\"3\")"]),
    ]
    let config = KoVoidMergeTransformConfig(minSelectPercent: 100, maxSelectPercent: 100, maxBranchesPerMethod: 3)
    let result = KoVoidMergePlanner(seed: 42, config: config).build(from: methods)
    guard let plan = result.plans.first else {
      XCTFail("missing plan")
      return
    }
    XCTAssertFalse(plan.paramName.hasPrefix("ko_"))
    XCTAssertTrue(KoBasicParamType(typeText: plan.paramTypeText) != nil)
    let rendered = KoVoidMergeCodeGen.renderMethod(plan)
    XCTAssertTrue(rendered.contains("func \(plan.mergedMethodName)(_ \(plan.paramName): \(plan.paramTypeText))"))
  }

  func testMultiLineClosureBodyPreservesLogic() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_start() {
            ko_set("loginReachable", true)
            ko_set("loginMonitor", ko_networkMonitor() { reachable in
                KoKernel.ko_shared.ko_set("loginReachable", reachable)
            })
        }
        func ko_stop() {
            (ko_get("loginMonitor") as? NWPathMonitor)?.cancel()
        }
        func ko_use() { ko_start(); ko_stop() }
    }
    """
    let tree = Parser.parse(source: source)
    let methods = KoVoidMergeMethodCollector(file: "KoUnit.swift", source: source).collect(tree: tree)
    XCTAssertEqual(methods.first(where: { $0.name == "ko_start" })?.bodyStatements.count, 1)
    let startBody = methods.first(where: { $0.name == "ko_start" })!.bodyStatements[0]
    XCTAssertTrue(startBody.contains("ko_set(\"loginReachable\", true)"))
    XCTAssertTrue(startBody.contains("ko_networkMonitor()"))
    let plan = KoVoidMergePlan(
      insertFile: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeProbe",
      paramName: "mode",
      paramTypeText: "Int",
      branches: [
        KoVoidMergeBranch(
          originalMethodName: "ko_start",
          sourceFile: "KoUnit.swift",
          discriminatorLiteral: "1",
          compareLiteral: "1",
          bodyStatements: methods.first(where: { $0.name == "ko_start" })!.bodyStatements
        ),
        KoVoidMergeBranch(
          originalMethodName: "ko_stop",
          sourceFile: "KoUnit.swift",
          discriminatorLiteral: "2",
          compareLiteral: "2",
          bodyStatements: methods.first(where: { $0.name == "ko_stop" })!.bodyStatements
        ),
      ]
    )
    let rendered = KoVoidMergeCodeGen.renderMethod(plan)
    XCTAssertTrue(rendered.contains("ko_networkMonitor() { reachable in"))
    XCTAssertTrue(rendered.contains("KoKernel.ko_shared.ko_set(\"loginReachable\", reachable)"))
    let out = VoidMergeTestSupport.apply(source: source, plans: [plan])
    XCTAssertFalse(out.contains("func ko_start()"))
    XCTAssertFalse(out.contains("func ko_stop()"))
  }

  func testPlannerMergesAcrossFilesForSameExtendedType() {
    let methods = [
      VoidMergeTestSupport.method("ko_alpha", file: "KoKernel.swift", body: ["ko_flag(\"a\")"]),
      VoidMergeTestSupport.method("ko_beta", file: "KoLoginSetup.swift", body: ["ko_flag(\"b\")"]),
    ]
    let config = KoVoidMergeTransformConfig(minSelectPercent: 100, maxSelectPercent: 100, maxBranchesPerMethod: 3)
    let result = KoVoidMergePlanner(seed: 3, config: config).build(from: methods)
    XCTAssertEqual(result.mergedGroups, 1)
    let plan = result.plans[0]
    XCTAssertEqual(Set(plan.branches.map(\.sourceFile)), Set(["KoKernel.swift", "KoLoginSetup.swift"]))
    XCTAssertEqual(plan.insertFile, "KoKernel.swift")
  }

  func testCrossFileMergeRewritesBothFiles() {
    let plan = KoVoidMergePlan(
      insertFile: "KoKernel.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeRoute",
      paramName: "channel",
      paramTypeText: "String",
      branches: [
        VoidMergeTestSupport.branch("ko_alpha", file: "KoKernel.swift", literal: "\"A1\"", body: ["ko_flag(\"a\")"]),
        VoidMergeTestSupport.branch("ko_beta", file: "KoOther.swift", literal: "\"B2\"", body: ["ko_flag(\"b\")"]),
      ]
    )
    let kernelSource = """
    import UIKit
    class KoKernel {
        func ko_alpha() { ko_flag("a") }
        func ko_useA() { ko_alpha() }
    }
    """
    let otherSource = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_beta() { ko_flag("b") }
        func ko_useB() { ko_beta() }
    }
    """
    let out = VoidMergeTestSupport.applyAll(
      sources: ["KoKernel.swift": kernelSource, "KoOther.swift": otherSource],
      plans: [plan]
    )
    XCTAssertTrue(out["KoKernel.swift"]!.contains("func ko_mergeRoute(_ channel: String)"))
    XCTAssertFalse(out["KoKernel.swift"]!.contains("func ko_alpha()"))
    XCTAssertFalse(out["KoOther.swift"]!.contains("func ko_beta()"))
    XCTAssertFalse(out["KoOther.swift"]!.contains("func ko_mergeRoute"))
    XCTAssertTrue(out["KoKernel.swift"]!.contains("ko_mergeRoute(\"A1\")"))
    XCTAssertTrue(out["KoOther.swift"]!.contains("ko_mergeRoute(\"B2\")"))
  }

  func testBodySliceCapturesTrailingKoSplitEndMarker() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_webSetupNotifications() {
            for name in names {
                nc.addObserver(self, selector: #selector(foo), name: name, object: nil)
            }
            // ko-split:end notif_register
        }
    }
    """
    let tree = Parser.parse(source: source)
    guard
      let ext = tree.statements.last?.item.as(ExtensionDeclSyntax.self),
      let method = ext.memberBlock.members.first?.decl.as(FunctionDeclSyntax.self),
      let body = method.body
    else {
      XCTFail("missing body")
      return
    }
    let start = body.leftBrace.endPosition.utf8Offset
    let end = body.rightBrace.position.utf8Offset
    let leading = body.rightBrace.leadingTrivia.description
    let extracted = KoVoidMergeBodyExtractor.bodyInteriorSource(from: body, in: source)
    XCTAssertTrue(extracted.contains("// ko-split:end notif_register"), "extracted=\(extracted)\nstart=\(start) end=\(end)\nleading=\(leading)")
  }

  func testKoSplitStyleBodyPreservesIndentInMergedBranch() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_webSetupNotifications() {
            // ko-split:start notif_names  name:ko_webSetupNotificationsNames  in:() out:[Notification.Name] bind:names  closure:yes note:names
            let names: [Notification.Name] = [
                UIApplication.userDidTakeScreenshotNotification,
                UIScreen.capturedDidChangeNotification,
            ]
            // ko-split:end notif_names

            // ko-split:start notif_register  name:ko_webSetupNotificationsRegister  in:(_ names: [Notification.Name]) out:Void  closure:yes note:register
            let nc = NotificationCenter.default
            for name in names {
                nc.addObserver(self, selector: #selector(ko_objc_webOnNotification(_:)), name: name, object: nil)
            }
            // ko-split:end notif_register
        }
        func ko_loginStopNetworkMonitor() {
            (ko_get("loginMonitor") as? NWPathMonitor)?.cancel()
            ko_set("loginMonitor", nil)
        }
        func ko_use() { ko_webSetupNotifications(); ko_loginStopNetworkMonitor() }
    }
    """
    let tree = Parser.parse(source: source)
    let methods = KoVoidMergeMethodCollector(file: "KoUnit.swift", source: source).collect(tree: tree)
    let notif = methods.first(where: { $0.name == "ko_webSetupNotifications" })!
    XCTAssertTrue(notif.bodyStatements.joined().contains("// ko-split:end notif_register"))
    let stop = methods.first(where: { $0.name == "ko_loginStopNetworkMonitor" })!
    let plan = KoVoidMergePlan(
      insertFile: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeInstance",
      paramName: "values",
      paramTypeText: "Double",
      branches: [
        KoVoidMergeBranch(
          originalMethodName: "ko_webSetupNotifications",
          sourceFile: "KoUnit.swift",
          discriminatorLiteral: "2.090",
          compareLiteral: "2.090",
          bodyStatements: notif.bodyStatements
        ),
        KoVoidMergeBranch(
          originalMethodName: "ko_loginStopNetworkMonitor",
          sourceFile: "KoUnit.swift",
          discriminatorLiteral: "3.050",
          compareLiteral: "3.050",
          bodyStatements: stop.bodyStatements
        ),
      ]
    )
    let rendered = KoVoidMergeCodeGen.renderMethod(plan)
    let notifBranch = rendered
      .components(separatedBy: "} else if values == 3.050 {")
      .first ?? ""
    XCTAssertTrue(notifBranch.contains("            // ko-split:start notif_names"))
    XCTAssertTrue(notifBranch.contains("            let names: [Notification.Name] = ["))
    XCTAssertTrue(notifBranch.contains("                UIApplication.userDidTakeScreenshotNotification,"))
    XCTAssertTrue(notifBranch.contains("            let nc = NotificationCenter.default"))
    XCTAssertTrue(notifBranch.contains("            for name in names {"))
    XCTAssertTrue(notifBranch.contains("                nc.addObserver(self, selector: #selector(ko_objc_webOnNotification(_:)), name: name, object: nil)"))
    XCTAssertTrue(notifBranch.contains("// ko-split:end notif_register"))
    XCTAssertFalse(notifBranch.contains("                    let names"))
    XCTAssertFalse(notifBranch.contains("            for name in names {\n                        nc.addObserver"))
  }

  func testCrossFileMergeAddsMissingImports() {
    let plan = KoVoidMergePlan(
      insertFile: "KoWebSetup.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeOperation",
      paramName: "style",
      paramTypeText: "String",
      branches: [
        VoidMergeTestSupport.branch(
          "ko_webReview",
          file: "KoWebLogic.swift",
          literal: "\"2A\"",
          body: ["if let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene {",
                 "    SKStoreReviewController.requestReview(in: scene)",
                 "}"]
        ),
        VoidMergeTestSupport.branch("ko_webOther", file: "KoWebSetup.swift", literal: "\"29\"", body: ["ko_flag(\"x\")"]),
      ]
    )
    var texts = [
      "KoWebSetup.swift": """
      import UIKit
      @preconcurrency import WebKit
      extension KoKernel {
          func ko_webOther() { ko_flag("x") }
      }
      """,
      "KoWebLogic.swift": """
      import UIKit
      import StoreKit
      extension KoKernel {
          func ko_webReview() {
              if let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene {
                  SKStoreReviewController.requestReview(in: scene)
              }
          }
      }
      """,
    ]
    let sources = texts
    KoVoidMergeImportSync.apply(plans: [plan], fileTexts: &texts, sources: sources)
    XCTAssertTrue(texts["KoWebSetup.swift"]!.contains("import StoreKit"))
  }

  func testMergedMethodNamesAreGloballyUnique() {
    let existing = [
      VoidMergeTestSupport.method("ko_mergeRoute", body: ["ko_flag(\"x\")"]),
      VoidMergeTestSupport.method("ko_alpha", body: ["ko_flag(\"a\")"]),
      VoidMergeTestSupport.method("ko_beta", body: ["ko_flag(\"b\")"]),
      VoidMergeTestSupport.method("ko_gamma", body: ["ko_flag(\"c\")"]),
      VoidMergeTestSupport.method("ko_delta", body: ["ko_flag(\"d\")"]),
    ]
    let reserved = Set(existing.map(\.name))
    let config = KoVoidMergeTransformConfig(minSelectPercent: 100, maxSelectPercent: 100, maxBranchesPerMethod: 2)
    let result = KoVoidMergePlanner(seed: 11, config: config, reservedMethodNames: reserved).build(from: existing)
    let mergedNames = result.plans.map(\.mergedMethodName)
    XCTAssertEqual(Set(mergedNames).count, mergedNames.count)
    for name in mergedNames {
      XCTAssertFalse(reserved.contains(name))
      XCTAssertTrue(name.hasPrefix("ko_merge"))
    }
  }

  func testSemanticValidatorChecksBodyAndCallMapping() throws {
    let plan = KoVoidMergePlan(
      insertFile: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeRoute",
      paramName: "channel",
      paramTypeText: "String",
      branches: [
        VoidMergeTestSupport.branch("ko_alpha", literal: "\"A1\"", body: ["ko_flag(\"a\")"]),
        VoidMergeTestSupport.branch("ko_beta", literal: "\"B2\"", body: ["ko_flag(\"b\")"]),
      ]
    )
    let original = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_alpha() { ko_flag("a") }
        func ko_beta() { ko_flag("b") }
        func ko_use() { ko_alpha(); ko_beta() }
    }
    """
    let transformed = VoidMergeTestSupport.apply(source: original, plans: [plan])
    try KoVoidMergeSemanticValidator.validate(
      originalSources: ["KoUnit.swift": original],
      fileTexts: ["KoUnit.swift": transformed],
      plans: [plan]
    )
  }

  func testSemanticValidatorCountsNestedAndExternalCallsForBoolMerge() throws {
    let plan = KoVoidMergePlan(
      insertFile: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeConstraint",
      paramName: "flag",
      paramTypeText: "Bool",
      branches: [
        VoidMergeTestSupport.branch(
          "ko_bootstrapDeviceUuid",
          literal: "true",
          body: ["ko_set(\"uuid\", \"x\")"]
        ),
        VoidMergeTestSupport.branch(
          "ko_bootstrapDeviceSession",
          literal: "false",
          body: ["ko_set(\"token\", \"t\")"]
        ),
      ]
    )
    let original = """
    extension KoKernel {
        func ko_bootstrapDevice() {
            ko_bootstrapDeviceUuid()
        }
        func ko_bootstrapDeviceUuid() {
            ko_set("uuid", "x")
        }
        func ko_bootstrapDeviceSession() {
            ko_set("token", "t")
        }
        func ko_extra() {
            ko_bootstrapDeviceUuid()
        }
    }
    """
    let transformed = VoidMergeTestSupport.apply(source: original, plans: [plan])
    XCTAssertEqual(transformed.filter { $0 == "(" }.count, transformed.filter { $0 == ")" }.count, transformed)
    XCTAssertTrue(transformed.contains("ko_mergeConstraint(true)"), transformed)
    XCTAssertFalse(transformed.contains("ko_bootstrapDeviceUuid()"), transformed)
    try KoVoidMergeSemanticValidator.validate(
      originalSources: ["KoUnit.swift": original],
      fileTexts: ["KoUnit.swift": transformed],
      plans: [plan]
    )
  }

  func testSemanticValidatorCountsCallsInsideMergedBranchBody() throws {
    let plan = KoVoidMergePlan(
      insertFile: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeConstraint",
      paramName: "flag",
      paramTypeText: "Bool",
      branches: [
        VoidMergeTestSupport.branch(
          "ko_bootstrapDevice",
          literal: "true",
          body: ["ko_bootstrapDeviceUuid()"]
        ),
        VoidMergeTestSupport.branch(
          "ko_bootstrapDeviceUuid",
          literal: "false",
          body: ["ko_set(\"uuid\", \"x\")"]
        ),
      ]
    )
    let original = """
    extension KoKernel {
        func ko_bootstrapFoundation() {
            ko_bootstrapDeviceUuid()
            defer { ko_bootstrapDevice() }
        }
        func ko_bootstrapDevice() {
            ko_bootstrapDeviceUuid()
        }
        func ko_bootstrapDeviceUuid() {
            ko_set("uuid", "x")
        }
    }
    """
    let transformed = VoidMergeTestSupport.apply(source: original, plans: [plan])
    try KoVoidMergeSemanticValidator.validate(
      originalSources: ["KoUnit.swift": original],
      fileTexts: ["KoUnit.swift": transformed],
      plans: [plan]
    )
  }

  func testValidatorRejectsUnresolvedRemovedCall() {
    let plan = KoVoidMergePlan(
      insertFile: "KoUnit.swift",
      extendedType: "KoKernel",
      isStatic: false,
      mergedMethodName: "ko_mergeRoute",
      paramName: "channel",
      paramTypeText: "String",
      branches: [
        VoidMergeTestSupport.branch("ko_alpha", literal: "\"A1\"", body: ["ko_flag(\"a\")"]),
        VoidMergeTestSupport.branch("ko_beta", literal: "\"B2\"", body: ["ko_flag(\"b\")"]),
      ]
    )
    let badText = ["KoUnit.swift": "extension KoKernel { func ko_use() { ko_alpha() } }"]
    XCTAssertThrowsError(try KoVoidMergeValidator.validate(fileTexts: badText, plans: [plan]))
  }
}
