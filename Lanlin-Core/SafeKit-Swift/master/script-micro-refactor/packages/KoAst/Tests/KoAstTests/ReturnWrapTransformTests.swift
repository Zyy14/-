import XCTest
@testable import KoAst

final class ReturnWrapVoidTests: XCTestCase {
  func testVoidToTypedSkipsNestedLocalFunctionBareReturns() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_runSteps() {
            func run(_ index: Int) {
                if index >= 1 {
                    return
                }
                run(index + 1)
            }
            run(0)
        }
    }
    """
    let plan = KoReturnWrapPlan(
      method: ReturnWrapTestSupport.method("ko_runSteps"),
      strategy: .voidToTyped(newReturnType: "String", literalSeed: 81)
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("func ko_runSteps() -> String"), out)
    // Nested void function must keep bare return, not return "".
    XCTAssertFalse(out.contains("return \"\""), out)
    XCTAssertTrue(out.contains("return"), out)
  }

  func testVoidToTypedAddsReturnTypeAndFillsReturns() {
    let source = ReturnWrapTestSupport.wrap(
      """
      guard false else { return }
      print("x")
      """,
      method: "ko_void"
    )
    let plan = KoReturnWrapPlan(
      method: ReturnWrapTestSupport.method("ko_void"),
      strategy: .voidToTyped(newReturnType: "Int", literalSeed: 7)
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    let expected = ReturnWrapTestSupport.expectedVoidLiterals(returnType: "Int", literalSeed: 7, count: 2)
    XCTAssertTrue(out.contains("func ko_void() -> Int"))
    for literal in expected {
      XCTAssertTrue(out.contains("return \(literal)"))
    }
  }

  func testVoidToTypedDemotesVoidIIFEReturnThenFillsLiteral() {
    let source = ReturnWrapTestSupport.wrap(
      """
      return ({ () -> Void in
          print("side")
      })()
      """,
      method: "ko_void_iife"
    )
    let plan = KoReturnWrapPlan(
      method: ReturnWrapTestSupport.method("ko_void_iife"),
      strategy: .voidToTyped(newReturnType: "Data?", literalSeed: 11)
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    let expected = ReturnWrapTestSupport.expectedVoidLiterals(returnType: "Data?", literalSeed: 11, count: 1)
    XCTAssertTrue(out.contains("func ko_void_iife() -> Data?"))
    XCTAssertTrue(out.contains("({ () -> Void in"))
    XCTAssertFalse(out.contains("return ({ () -> Void in"))
    XCTAssertTrue(out.contains("return \(expected[0])"))
  }
}

final class ReturnWrapCollectionTests: XCTestCase {
  private let stringExtra = [ReturnWrapTestSupport.schema("ko_e0", "String")]
  private let intExtra = [ReturnWrapTestSupport.schema("ko_e0", "Int")]

  func testArrayWrapUpdatesReturnAndCallSite() {
    let source = ReturnWrapTestSupport.wrapWithCaller(
      "return \"ok\"",
      caller: "let v = ko_value()"
    )
    let wrapSeed: UInt64 = 3
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_value",
      returnType: "String",
      kind: .array,
      extraSchemas: stringExtra,
      wrapSeed: wrapSeed
    )
    let wrapped = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "\"ok\"",
      kind: .array,
      returnType: "String",
      extraSchemas: stringExtra,
      wrapSeed: wrapSeed
    )
    var out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    out = ReturnWrapTestSupport.applyCalls(source: out, plan: plan)
    XCTAssertTrue(out.contains("func ko_value() -> [String]"))
    XCTAssertTrue(out.contains("return \(wrapped)"))
    XCTAssertTrue(out.contains("(ko_value().first!)"))
  }

  func testDictionaryWrap() {
    let boolExtra = [ReturnWrapTestSupport.schema("ko_e0", "Bool")]
    let wrapSeed: UInt64 = 5
    let source = ReturnWrapTestSupport.wrap("return 1", method: "ko_num", returnClause: " -> Int")
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_num",
      returnType: "Int",
      kind: .dictionary,
      extraSchemas: boolExtra,
      wrapSeed: wrapSeed
    )
    let wrapped = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "1",
      kind: .dictionary,
      returnType: "Int",
      extraSchemas: boolExtra,
      wrapSeed: wrapSeed
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("func ko_num() -> [String: Any]"))
    XCTAssertTrue(out.contains("return \(wrapped)"))
  }

  func testTupleWrap() {
    let intExtra = [ReturnWrapTestSupport.schema("ko_e0", "Int")]
    let wrapSeed: UInt64 = 2
    let source = ReturnWrapTestSupport.wrap("return true", method: "ko_bool_val", returnClause: " -> Bool")
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_bool_val",
      returnType: "Bool",
      kind: .tuple,
      extraSchemas: intExtra,
      wrapSeed: wrapSeed
    )
    let wrapped = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "true",
      kind: .tuple,
      returnType: "Bool",
      extraSchemas: intExtra,
      wrapSeed: wrapSeed
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("func ko_bool_val() -> (Bool, Int)"))
    XCTAssertTrue(out.contains("return \(wrapped)"))
  }

  func testSetWrapSingleElement() {
    let source = ReturnWrapTestSupport.wrap("return \"x\"", method: "ko_one", returnClause: " -> String")
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_one",
      returnType: "String",
      kind: .set,
      extraSchemas: [],
      wrapSeed: 1
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("func ko_one() -> Set<String>"))
    XCTAssertTrue(out.contains("return Set([\"x\"])"))
  }
}

final class ReturnWrapOptionalTests: XCTestCase {
  private let stringExtra = [ReturnWrapTestSupport.schema("ko_e0", "String")]
  private let intExtra = [ReturnWrapTestSupport.schema("ko_e0", "Int")]

  func testArrayWrapNilOptionalUsesTypedLiteralAndSafeUnwrap() {
    let wrapSeed: UInt64 = 11
    let source = ReturnWrapTestSupport.wrapWithCaller(
      "return nil",
      caller: "let v = ko_value()",
      returnClause: " -> String?"
    )
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_value",
      returnType: "String?",
      kind: .array,
      extraSchemas: stringExtra,
      wrapSeed: wrapSeed
    )
    let wrapped = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "nil",
      kind: .array,
      returnType: "String?",
      extraSchemas: stringExtra,
      wrapSeed: wrapSeed
    )
    var out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    out = ReturnWrapTestSupport.applyCalls(source: out, plan: plan)
    XCTAssertTrue(out.contains("func ko_value() -> [String?]"))
    XCTAssertTrue(out.contains("return \(wrapped)"))
    XCTAssertTrue(out.contains("(ko_value().first.flatMap({ $0 }))"))
    XCTAssertFalse(out.contains(".first!"))
  }

  func testDictionaryWrapNilOptionalUsesOptionalCast() {
    let boolExtra = [ReturnWrapTestSupport.schema("ko_e0", "Bool")]
    let wrapSeed: UInt64 = 13
    let source = ReturnWrapTestSupport.wrapWithCaller(
      "return nil",
      caller: "let v = ko_opt()",
      method: "ko_opt",
      returnClause: " -> Int?"
    )
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_opt",
      returnType: "Int?",
      kind: .dictionary,
      extraSchemas: boolExtra,
      wrapSeed: wrapSeed
    )
    let wrapped = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "nil",
      kind: .dictionary,
      returnType: "Int?",
      extraSchemas: boolExtra,
      wrapSeed: wrapSeed
    )
    var out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    out = ReturnWrapTestSupport.applyCalls(source: out, plan: plan)
    XCTAssertTrue(out.contains("return \(wrapped)"))
    XCTAssertTrue(out.contains("ko_opt()[\"ko_v0\"] as? Int"))
    XCTAssertFalse(out.contains("as!"))
  }

  func testCollectionWrapGuardNilPayloadUsesTypedNilNotRandomLiteral() {
    let wrapSeed: UInt64 = 17
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_getConfigPrepareKey(_ dict: [String: String]) -> String? {
            guard let key3 = dict["k3"] else {
                return nil
            }
            guard let key2 = dict["k2"] else {
                return nil
            }
            return key2 + key3
        }
    }
    """
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_getConfigPrepareKey",
      returnType: "String?",
      kind: .array,
      extraSchemas: stringExtra,
      wrapSeed: wrapSeed
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("return [nil as String?"), out)
    XCTAssertFalse(out.contains("return [\"48\""), out)
    XCTAssertFalse(out.contains("return [\"C1\""), out)
  }

  func testTupleWrapNilOptionalKeepsTupleElement() {
    let wrapSeed: UInt64 = 17
    let source = ReturnWrapTestSupport.wrap("return nil", method: "ko_opt", returnClause: " -> String?")
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_opt",
      returnType: "String?",
      kind: .tuple,
      extraSchemas: intExtra,
      wrapSeed: wrapSeed
    )
    let wrapped = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "nil",
      kind: .tuple,
      returnType: "String?",
      extraSchemas: intExtra,
      wrapSeed: wrapSeed
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("func ko_opt() -> (String?, Int)"))
    XCTAssertTrue(out.contains("return \(wrapped)"))
  }

  func testCarrierWrapNilOptionalPayload() {
    let wrapSeed: UInt64 = 19
    let source = ReturnWrapTestSupport.wrap("return nil", method: "ko_opt", returnClause: " -> String?")
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_OPT",
      payloadProperty: "content",
      payloadType: "String?",
      extraProperties: [ReturnWrapTestSupport.schema("factor", "Int")]
    )
    let plan = KoReturnWrapPlan(
      method: ReturnWrapTestSupport.method("ko_opt", isVoid: false, returnType: "String?"),
      strategy: .carrier(carrier, wrapSeed: wrapSeed, access: KoReturnWrapAccess(suffix: ".content"))
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("init()"))
    XCTAssertTrue(out.contains("init(content: String?)"))
    XCTAssertTrue(out.contains("var retWrap = KoRRet_OPT") || out.contains("KoRRet_OPT(content:"))
    XCTAssertTrue(out.contains("retWrap.factor =") || out.contains("factor:"))
  }
}

final class ReturnWrapCarrierTests: XCTestCase {
  func testCarrierStructUsesWordBankAndCustomInit() {
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_ABCD",
      payloadProperty: "content",
      payloadType: "String",
      extraProperties: [
        ReturnWrapTestSupport.schema("factor", "Int"),
        ReturnWrapTestSupport.schema("active", "Bool"),
      ]
    )
    let rendered = KoReturnWrapCarrierCodegen.render(carrier)
    XCTAssertTrue(rendered.contains("var content: String"))
    XCTAssertTrue(rendered.contains("var factor: Int = 0"))
    XCTAssertTrue(rendered.contains("var active: Bool = false"))
    XCTAssertTrue(rendered.contains("init(content: String)"))
    XCTAssertFalse(rendered.contains("ko_"))
    XCTAssertFalse(rendered.contains("init(content: String, factor:"))
  }

  func testCarrierClassOptionalPayloadInitSetsNil() {
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_OPT",
      payloadProperty: "order",
      payloadType: "Optional<UIViewController>",
      extraProperties: [ReturnWrapTestSupport.schema("email", "Double")],
      isClass: true
    )
    let rendered = KoReturnWrapCarrierCodegen.render(carrier)
    XCTAssertTrue(rendered.contains("init() {"))
    XCTAssertTrue(rendered.contains("self.order = nil"))
  }

  func testCarrierClassRender() {
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_CLS",
      payloadProperty: "content",
      payloadType: "String",
      extraProperties: [ReturnWrapTestSupport.schema("factor", "Int")],
      isClass: true
    )
    let rendered = KoReturnWrapCarrierCodegen.render(carrier)
    XCTAssertTrue(rendered.hasPrefix("class KoRRet_CLS"))
    XCTAssertTrue(rendered.contains("init(content: String)"))
  }

  func testPlannerRandomizesCarrierKind() {
    let methods = (0..<20).map { index in
      KoReturnWrapCollectedMethod(
        name: "ko_value_\(index)",
        file: "KoUnit.swift",
        isStatic: false,
        hasObjcAttribute: false,
        isOverride: false,
        returnTypeText: "String"
      )
    }
    var sawStruct = false
    var sawClass = false
    for seed in 0..<64 {
      let planner = KoReturnWrapPlanner(seed: UInt64(seed), config: .fallback)
      for plan in planner.build(from: methods).plans {
        guard case let .carrier(carrier, _, _) = plan.strategy else { continue }
        if carrier.isClass { sawClass = true } else { sawStruct = true }
      }
      if sawStruct && sawClass { break }
    }
    XCTAssertTrue(sawStruct)
    XCTAssertTrue(sawClass)
  }

  func testCarrierWrapAddsStructAndPayload() {
    let wrapSeed: UInt64 = 1
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_ABCD",
      payloadProperty: "content",
      payloadType: "String",
      extraProperties: [ReturnWrapTestSupport.schema("factor", "Int")]
    )
    let source = ReturnWrapTestSupport.wrapWithCaller(
      "return \"payload\"",
      caller: "let v = ko_value()"
    )
    let plan = KoReturnWrapPlan(
      method: ReturnWrapTestSupport.method("ko_value", isVoid: false),
      strategy: .carrier(carrier, wrapSeed: wrapSeed, access: KoReturnWrapAccess(suffix: ".content"))
    )
    let wrapped = ReturnWrapTestSupport.expectedCarrierWrap(
      payload: "\"payload\"",
      carrier: carrier,
      wrapSeed: wrapSeed
    )
    var out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    out = ReturnWrapTestSupport.applyCalls(source: out, plan: plan)
    XCTAssertTrue(out.contains("struct KoRRet_ABCD"))
    XCTAssertTrue(out.contains("func ko_value() -> KoRRet_ABCD"))
    XCTAssertTrue(out.contains("retWrap.factor ="))
    XCTAssertTrue(out.contains("ko_value().content"))
    XCTAssertTrue(out.contains("var retWrap = KoRRet_ABCD"))
    XCTAssertTrue(out.contains("return retWrap") || out.contains("return \(wrapped)"))
  }

  func testCarrierWrapExpandedStatements() {
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_EXP",
      payloadProperty: "option",
      payloadType: "String?",
      extraProperties: [
        ReturnWrapTestSupport.schema("context", "String"),
        ReturnWrapTestSupport.schema("topic", "Int"),
      ]
    )
    let extras = KoReturnWrapExtraLiteralSource(seed: 1).slots(from: carrier.extraProperties)
    let outcome = KoReturnWrapCarrierCodegen.wrap(
      "ko_getHost(vc, \"web\") as? KoWebView",
      carrier: carrier,
      extraSlots: extras,
      useClosure: false
    )
    guard case let .statements(lines) = outcome else {
      return XCTFail("expected expanded statements")
    }
    XCTAssertEqual(lines.count, 4)
    XCTAssertTrue(lines[0].contains("var retWrap = KoRRet_EXP"))
    XCTAssertTrue(lines[1].contains("retWrap.context ="))
    XCTAssertEqual(lines.last, "return retWrap")
    XCTAssertFalse(lines.joined(separator: "\n").contains("}()"))
  }

  func testCarrierWrapClosureExpression() {
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_CLS",
      payloadProperty: "option",
      payloadType: "String?",
      extraProperties: [ReturnWrapTestSupport.schema("context", "String")]
    )
    let extras = KoReturnWrapExtraLiteralSource(seed: 1).slots(from: carrier.extraProperties)
    let outcome = KoReturnWrapCarrierCodegen.wrap(
      "\"x\"",
      carrier: carrier,
      extraSlots: extras,
      useClosure: true
    )
    guard case let .expression(text) = outcome else {
      return XCTFail("expected closure expression")
    }
    XCTAssertTrue(text.contains("}()"))
    XCTAssertTrue(text.contains("var retWrap ="))
  }

  func testCarrierWrapIndentMatchesReturnSite() {
    let wrapSeed: UInt64 = 1
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_IND",
      payloadProperty: "option",
      payloadType: "KoWebView?",
      extraProperties: [
        ReturnWrapTestSupport.schema("context", "String"),
        ReturnWrapTestSupport.schema("topic", "Int"),
      ]
    )
    let source = """
    import UIKit
    class KoKernel {}
    class KoWebView: UIView {}
    extension KoKernel {
        func ko_webView(_ vc: UIViewController) -> KoWebView? {
            return ko_getHost(vc, "web") as? KoWebView
        }
    }
    """
    let plan = KoReturnWrapPlan(
      method: ReturnWrapTestSupport.method(
        "ko_webView",
        isVoid: false,
        returnType: "KoWebView?",
        file: "KoWebSetup.swift"
      ),
      strategy: .carrier(carrier, wrapSeed: wrapSeed, access: KoReturnWrapAccess(suffix: ".option"))
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan, path: "KoWebSetup.swift")
    XCTAssertTrue(out.contains("var retWrap = KoRRet_IND"), out)
    XCTAssertTrue(out.contains("retWrap.context ="), out)
    XCTAssertFalse(out.contains("{\nvar retWrap"), out)
    let hasClosure = out.contains("}()")
    let hasExpanded = out.contains("return retWrap")
    XCTAssertTrue(hasClosure || hasExpanded, out)
  }

  func testCarrierWrapRewritesReturnFalseInSwitchDefault() {
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_FLAG",
      payloadProperty: "delay",
      payloadType: "Bool",
      extraProperties: [ReturnWrapTestSupport.schema("center", "Bool")]
    )
    let source = """
    class KoKernel {
        @discardableResult func ko_webHandleScriptLifecycle(_ vc: UIViewController, name: String, body: Any) -> Bool {
            switch name {
            case "EnableEdgePan":
                ko_flag()
            default:
                return false
            }
            return true
        }
        func ko_flag() {}
    }
    """
    let plan = KoReturnWrapPlan(
      method: ReturnWrapTestSupport.method(
        "ko_webHandleScriptLifecycle",
        isVoid: false,
        returnType: "Bool",
        file: "T.swift"
      ),
      strategy: .carrier(carrier, wrapSeed: 1, access: KoReturnWrapAccess(suffix: ".delay"))
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan, path: "T.swift")
    XCTAssertFalse(out.contains("return false"), out)
    XCTAssertTrue(out.contains("var retWrap = KoRRet_FLAG(delay: false)"), out)
    XCTAssertTrue(out.contains("return retWrap"), out)
  }

  func testCarrierWrapDoesNotRedeclareExistingHolderLocal() {
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_URL",
      payloadProperty: "space",
      payloadType: "String",
      extraProperties: [ReturnWrapTestSupport.schema("direction", "Double")]
    )
    let source = """
    class KoKernel {
        func ko_get(_ key: String) -> Any? { nil }
        func ko_KoWebLogicResolveUrlCandidate(_ key: String, needsValidUrl: Bool) -> String {
            let holder = KoKernel.ko_shared.ko_get(key)
            if holder is String == false { return "" }
            let candidate = holder as! String
            if candidate.isEmpty { return "" }
            return candidate
        }
    }
    """
    let plan = KoReturnWrapPlan(
      method: ReturnWrapTestSupport.method(
        "ko_KoWebLogicResolveUrlCandidate",
        isVoid: false,
        returnType: "String",
        file: "T.swift"
      ),
      strategy: .carrier(carrier, wrapSeed: 2, access: KoReturnWrapAccess(suffix: ".space"))
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan, path: "T.swift")
    XCTAssertTrue(out.contains("let holder = KoKernel.ko_shared.ko_get(key)"), out)
    XCTAssertTrue(out.contains("var retWrap = KoRRet_URL"), out)
    XCTAssertFalse(out.contains("var holder = KoRRet_URL"), out)
  }
}

final class ReturnWrapDictionaryPayloadTests: XCTestCase {
  func testDictionaryWrapQualifiesZeroPayloadForEdgeInsets() {
    let wrapped = KoReturnWrapLiteralFactory.wrapExpression(
      ".zero",
      kind: .dictionary,
      originalType: "UIEdgeInsets",
      extras: [KoReturnWrapExtraSlot(key: "ko_e0", typeText: "Double", literal: "3.30")]
    )
    XCTAssertTrue(wrapped.contains("UIEdgeInsets.zero"), wrapped)
    XCTAssertFalse(wrapped.contains("\"ko_v0\": .zero"), wrapped)
  }

  func testDictionaryWrapTypedNilForBareOptionalNone() {
    let wrapped = KoReturnWrapLiteralFactory.wrapExpression(
      "Optional.none",
      kind: .dictionary,
      originalType: "UIViewController?",
      extras: [KoReturnWrapExtraSlot(key: "ko_e0", typeText: "Double", literal: "0.552")]
    )
    XCTAssertTrue(wrapped.contains("nil as UIViewController?"), wrapped)
    XCTAssertFalse(wrapped.contains("Optional.none"), wrapped)
  }

  func testDictionaryWrapCastsOptionalSomePayloadToAny() {
    let wrapped = KoReturnWrapLiteralFactory.wrapExpression(
      "Optional.some(resolved)",
      kind: .dictionary,
      originalType: "UIViewController?",
      extras: [KoReturnWrapExtraSlot(key: "ko_e0", typeText: "Double", literal: "0.524")]
    )
    XCTAssertTrue(wrapped.contains("(resolved as Any)"), wrapped)
    XCTAssertFalse(wrapped.contains("Optional.some"), wrapped)
  }
}
