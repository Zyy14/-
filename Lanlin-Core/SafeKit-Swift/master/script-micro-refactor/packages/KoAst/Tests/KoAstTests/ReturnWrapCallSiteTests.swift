import XCTest
@testable import KoAst

final class ReturnWrapCallSiteTests: XCTestCase {
  func testDictionaryCallSiteUnwrap() {
    let schemas = [ReturnWrapTestSupport.schema("ko_e0", "Bool")]
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_num",
      returnType: "Int",
      kind: .dictionary,
      extraSchemas: schemas,
      wrapSeed: 1
    )
    let source = ReturnWrapTestSupport.wrapWithCaller(
      "return 9",
      caller: "let v = ko_num()",
      method: "ko_num",
      returnClause: " -> Int"
    )
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("ko_num()[\"ko_v0\"] as! Int"))
  }

  func testTupleCallSiteUnwrap() {
    let schemas = [ReturnWrapTestSupport.schema("ko_e0", "Int")]
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_flag",
      returnType: "Bool",
      kind: .tuple,
      extraSchemas: schemas,
      wrapSeed: 1
    )
    let source = ReturnWrapTestSupport.wrapWithCaller(
      "return true",
      caller: "let v = ko_flag()",
      method: "ko_flag",
      returnClause: " -> Bool"
    )
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("ko_flag().0"))
  }

  func testSetCallSiteUnwrap() {
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_one",
      returnType: "String",
      kind: .set,
      extraSchemas: [],
      wrapSeed: 1
    )
    let source = ReturnWrapTestSupport.wrapWithCaller(
      "return \"z\"",
      caller: "let v = ko_one()",
      method: "ko_one",
      returnClause: " -> String"
    )
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("(ko_one().first!)"))
  }

  func testCarrierCallSiteUnwrap() {
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_CALL",
      payloadProperty: "content",
      payloadType: "String",
      extraProperties: [ReturnWrapTestSupport.schema("factor", "Int")]
    )
    let plan = KoReturnWrapPlan(
      method: ReturnWrapTestSupport.method("ko_payload", isVoid: false),
      strategy: .carrier(carrier, wrapSeed: 1, access: KoReturnWrapAccess(suffix: ".content"))
    )
    let source = ReturnWrapTestSupport.wrapWithCaller(
      "return \"data\"",
      caller: "let v = ko_payload()",
      method: "ko_payload"
    )
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("ko_payload().content"))
  }

  func testSelfMemberCallUnwrap() {
    let schemas = [ReturnWrapTestSupport.schema("ko_e0", "String")]
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_value",
      returnType: "String",
      kind: .array,
      extraSchemas: schemas,
      wrapSeed: 1
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_value() -> String { return "x" }
        func ko_caller() {
            let v = self.ko_value()
        }
    }
    """
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("(self.ko_value().first!)"))
  }

  func testTupleCallSiteKeepsSpaceBeforeElse() {
    let schemas = [ReturnWrapTestSupport.schema("ko_e0", "Int")]
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_webView",
      returnType: "KoWebView?",
      kind: .tuple,
      extraSchemas: schemas,
      wrapSeed: 1
    )
    let source = """
    import UIKit
    class KoKernel {}
    class KoWebView: UIView {}
    extension KoKernel {
        func ko_webView(_ vc: UIViewController) -> KoWebView? { return nil }
        func ko_eval(_ vc: UIViewController) {
            guard let web = ko_webView(vc) else { return }
            _ = web
        }
    }
    """
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("(ko_webView(vc).0) else") || out.contains("ko_webView(vc).0 else"))
    XCTAssertFalse(out.contains(".0else"))
  }

  func testDictionaryUnwrapPreservesMemberChain() {
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_ordersList",
      returnType: "[[String]]",
      kind: .dictionary,
      extraSchemas: [ReturnWrapTestSupport.schema("ko_e0", "Int")],
      wrapSeed: 1
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_ordersList() -> [[String]] { return [] }
        func ko_save() {
            let arr = ko_ordersList().map { $0[0] }
            _ = arr
        }
    }
    """
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(
      out.contains("(ko_ordersList()[\"ko_v0\"] as! [[String]]).map")
        || out.contains("(ko_ordersList()[\"ko_v0\"] as! [[String]]) .map")
    )
    XCTAssertFalse(out.contains("]] .map"))
  }

  func testDictionaryCallUnwrapKeepsNewlineAfterPreviousStatement() {
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_keychainSave",
      returnType: "Bool",
      kind: .dictionary,
      extraSchemas: [ReturnWrapTestSupport.schema("ko_e0", "Int")],
      wrapSeed: 1
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_bootstrap() {
            let newId = UUID().uuidString
            ko_keychainSave("device-id", newId)
        }
        @discardableResult func ko_keychainSave(_ key: String, _ value: String) -> Bool {
            return true
        }
    }
    """
    let out = ReturnWrapTestSupport.applyCalls(
      source: ReturnWrapTestSupport.applyMethod(source: source, plan: plan),
      plan: plan
    )
    XCTAssertFalse(out.contains("uuidStringko_keychainSave"))
    XCTAssertFalse(out.contains("uuidString(ko_keychainSave"))
    XCTAssertFalse(out.contains("ko_keychainSave(\"device-id\", newId)[\"ko_v0\"]"))
    XCTAssertNotNil(
      out.range(
        of: #"let newId = UUID\(\)\.uuidString\s*\n\s*ko_keychainSave\("device-id", newId\)"#,
        options: .regularExpression
      )
    )
  }

  func testTupleWrappedCalleeImplicitReturnUnwrapsAtCallSite() {
    let schemas = [ReturnWrapTestSupport.schema("ko_e0", "String")]
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_webVc",
      returnType: "UIViewController?",
      kind: .tuple,
      extraSchemas: schemas,
      wrapSeed: 1,
      isStatic: true
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        static func ko_webVc() -> UIViewController? { return nil }
    }
    final class KoR102_1 {
        func ko_handleDidMoveToMainPagePrepVc() -> UIViewController? {
            KoKernel.ko_webVc()
        }
    }
    """
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("(KoKernel.ko_webVc().0)"))
    XCTAssertTrue(out.contains("func ko_handleDidMoveToMainPagePrepVc() -> UIViewController?"))
  }

  func testTupleWrappedCalleeMemberChainImplicitReturnUnwraps() {
    let schemas = [
      ReturnWrapTestSupport.schema("ko_e0", "String"),
      ReturnWrapTestSupport.schema("ko_e1", "CGFloat"),
    ]
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_webView",
      returnType: "KoWebView?",
      kind: .tuple,
      extraSchemas: schemas,
      wrapSeed: 1
    )
    let source = """
    import UIKit
    class KoKernel {}
    class KoWebView: UIView {}
    extension KoKernel {
        func ko_webView(_ vc: UIViewController, zone feature: CGFloat) -> KoWebView? { return nil }
    }
    final class KoR43F_2 {
        var ko_bridge = KoKernel()
        func ko_handleDidMoveToMainPagePrepWeb(
            error session: String, topic vc: UIViewController, policy interval: Int, memory factor: UInt
        ) -> KoWebView? {
            ko_bridge.ko_webView(vc, zone: 3.60)
        }
    }
    """
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(
      out.contains("(ko_bridge.ko_webView(vc, zone: 3.60).0)")
        || out.contains("(ko_bridge.ko_webView(vc, zone: 3.60) .0)")
    )
    XCTAssertTrue(out.contains("func ko_handleDidMoveToMainPagePrepWeb("))
    XCTAssertTrue(out.contains(") -> KoWebView?"))
  }

  func testTupleWrappedVoidSingleExpressionCallStaysDiscarded() {
    let schemas = [ReturnWrapTestSupport.schema("ko_e0", "Int")]
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_mark",
      returnType: "Bool",
      kind: .tuple,
      extraSchemas: schemas,
      wrapSeed: 1
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_sideEffect() {
            ko_mark()
        }
        func ko_mark() -> Bool { return true }
    }
    """
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("ko_mark()"))
    XCTAssertFalse(out.contains("ko_mark().0"))
  }

  func testParseExprUnwrapPreservesTupleArgumentNotInnerDot() {
    let combined = "(KoRA7D_3.ko_keychainSave(value: (\"device-id\", newId)).0)"
    let parsed = KoReturnWrapSyntaxFactory.parseExpr(combined).trimmedDescription
    // KoRegroupExprParser splits on every `.`; must not treat unwrap suffix as tuple-argument member.
    XCTAssertEqual(
      parsed,
      "(KoRA7D_3.ko_keychainSave(value: (\"device-id\", newId)).0)",
      "parseExpr should preserve full unwrap parentheses"
    )
  }

  func testTupleWrappedCalleeImplicitReturnUnwrapsInsideSingleExpressionClosure() {
    let schemas = [ReturnWrapTestSupport.schema("ko_e0", "String")]
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_webVc",
      returnType: "UIViewController?",
      kind: .tuple,
      extraSchemas: schemas,
      wrapSeed: 1,
      isStatic: true
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        static func ko_webVc() -> UIViewController? { return nil }
        func ko_makeVc() -> UIViewController? {
            let factory = { KoKernel.ko_webVc() }
            return factory()
        }
    }
    """
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("(KoKernel.ko_webVc().0)"))
  }

  func testTupleWrappedVoidStatementInsideClosureStaysDiscarded() {
    let schemas = [ReturnWrapTestSupport.schema("ko_e0", "Int")]
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_keychainSave",
      returnType: "Bool",
      kind: .tuple,
      extraSchemas: schemas,
      wrapSeed: 1,
      isStatic: true
    )
    let source = """
    import UIKit
    class KoKernel {}
    struct KoRA7D_3 {
        static func ko_keychainSave(value bundle: (String, String)) -> Bool {
            return true
        }
    }
    extension KoKernel {
        func ko_bootstrap() {
            let resolvedUuid: String = {
                let newId = UUID().uuidString
                KoRA7D_3.ko_keychainSave(value: ("device-id", newId))
                return newId
            }()
            _ = resolvedUuid
        }
    }
    """
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    // Discarded void-effect call inside multi-statement closure must not unwrap.
    XCTAssertFalse(
      out.contains("(\"device-id\", newId).0"),
      "unexpected unwrap on tuple argument:\n\(out)"
    )
    XCTAssertFalse(
      out.contains("(KoRA7D_3.ko_keychainSave(value: (\"device-id\", newId)).0)"),
      "discarded closure statement should not unwrap callee return:\n\(out)"
    )
    XCTAssertNotNil(
      out.range(
        of: #"KoRA7D_3\.ko_keychainSave\(value: \("device-id", newId\)\)"#,
        options: .regularExpression
      )
    )
  }

  func testSetWrappedVoidStatementUsesDiscardNotUnwrapSuffix() {
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_keychainSave",
      returnType: "Bool",
      kind: .set,
      extraSchemas: [],
      wrapSeed: 1
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_bootstrap() {
            let newId = UUID().uuidString
            ko_keychainSave("device-id", newId)
        }
        @discardableResult func ko_keychainSave(_ key: String, _ value: String) -> Bool {
            return true
        }
    }
    """
    let out = ReturnWrapTestSupport.applyCalls(
      source: ReturnWrapTestSupport.applyMethod(source: source, plan: plan),
      plan: plan
    )
    XCTAssertFalse(out.contains("uuidString(ko_keychainSave"))
    XCTAssertFalse(out.contains("ko_keychainSave(\"device-id\", newId).first"))
    XCTAssertNotNil(
      out.range(
        of: #"let newId = UUID\(\)\.uuidString\s*\n\s*ko_keychainSave\("device-id", newId\)"#,
        options: .regularExpression
      )
    )
  }
}
