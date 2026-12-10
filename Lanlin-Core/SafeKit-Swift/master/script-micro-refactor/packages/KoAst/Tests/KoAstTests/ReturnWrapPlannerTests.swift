import XCTest
@testable import KoAst

final class ReturnWrapPlannerTests: XCTestCase {
  func testPickPercentWithinRange() {
    let methods = (0..<20).map { ReturnWrapTestSupport.method("ko_m\($0)", isVoid: $0 % 2 == 0) }
    let result = KoReturnWrapPlanner(seed: 42, config: .fallback).build(from: methods)
    XCTAssertGreaterThanOrEqual(result.voidPicked, 1)
    XCTAssertLessThanOrEqual(result.voidPicked, 10)
    XCTAssertGreaterThanOrEqual(result.valuePicked, 1)
    XCTAssertLessThanOrEqual(result.valuePicked, 10)
  }

  func testCarrierStructNamesAreUniqueAcrossPlans() {
    let methods = (0..<80).map {
      ReturnWrapTestSupport.method("ko_carrier_\($0)", isVoid: false, returnType: "String")
    }
    let result = KoReturnWrapPlanner(seed: 202607081247, config: .fallback).build(from: methods)
    let carrierNames = result.plans.compactMap { plan -> String? in
      guard case let .carrier(carrier, _, _) = plan.strategy else { return nil }
      return carrier.structName
    }
    XCTAssertEqual(Set(carrierNames).count, carrierNames.count)
  }
}

final class ReturnWrapEligibilityTests: XCTestCase {
  func testVoidEligible() {
    XCTAssertTrue(KoReturnWrapEligibility.canFillVoid(ReturnWrapTestSupport.method()))
  }

  func testValueEligible() {
    XCTAssertTrue(KoReturnWrapEligibility.canWrapValue(ReturnWrapTestSupport.method(isVoid: false)))
  }

  func testExcludesObjc() {
    var method = ReturnWrapTestSupport.method()
    method = KoReturnWrapCollectedMethod(
      name: method.name,
      file: method.file,
      isStatic: false,
      hasObjcAttribute: true,
      isOverride: false,
      returnTypeText: nil
    )
    XCTAssertFalse(KoReturnWrapEligibility.canFillVoid(method))
  }

  func testExcludesNonKoPrefix() {
    let plain = KoReturnWrapCollectedMethod(
      name: "handleTap",
      file: "KoUnit.swift",
      isStatic: false,
      hasObjcAttribute: false,
      isOverride: false,
      returnTypeText: nil
    )
    XCTAssertFalse(KoReturnWrapEligibility.canFillVoid(plain))
    XCTAssertFalse(KoReturnWrapEligibility.canWrapValue(
      KoReturnWrapCollectedMethod(
        name: "fetchData",
        file: "KoUnit.swift",
        isStatic: false,
        hasObjcAttribute: false,
        isOverride: false,
        returnTypeText: "String"
      )
    ))
  }

  func testCollectorSkipsNonKoMethods() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func handleTap() {}
        func ko_ok() {}
        func ko_objc_bridge() {}
        func ko_runImpl() {}
    }
    """
    let collected = ReturnWrapTestSupport.collect(source)
    XCTAssertEqual(collected.map(\.name), ["ko_ok"])
  }

  func testMethodRewriterIgnoresNonKoEvenWithPlan() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func handleTap() {
            return
        }
    }
    """
    let plan = KoReturnWrapPlan(
      method: KoReturnWrapCollectedMethod(
        name: "handleTap",
        file: "KoUnit.swift",
        isStatic: false,
        hasObjcAttribute: false,
        isOverride: false,
        returnTypeText: nil
      ),
      strategy: .voidToTyped(newReturnType: "Int", literalSeed: 1)
    )
    XCTAssertNil(KoReturnWrapMethodRewriter.rewrite(source: source, plans: [plan], fileName: "KoUnit.swift"))
  }

  func testPlannerSkipsExcludedKoSyncMethods() {
    let methods = [
      ReturnWrapTestSupport.method("ko_flag", isVoid: true),
      ReturnWrapTestSupport.method("ko_ok", isVoid: true),
    ]
    let result = KoReturnWrapPlanner(seed: 1, config: .fallback).build(from: methods)
    XCTAssertTrue(result.plans.allSatisfy { $0.method.name != "ko_flag" })
  }

  func testCallRewriterIgnoresNonKoCalls() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_caller() {
            let v = handleTap()
        }
        func handleTap() -> String { return "x" }
    }
    """
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "handleTap",
      returnType: "String",
      kind: .array,
      extraSchemas: [ReturnWrapTestSupport.schema("ko_e0", "Int")],
      wrapSeed: 1
    )
    let catalog = KoReturnWrapPlanCatalog.build(plans: [plan])
    XCTAssertNil(KoReturnWrapCallRewriter.rewrite(source: source, catalog: catalog, fileName: "KoUnit.swift"))
  }

  func testCallRewriterUnwrapsClosureImplicitReturn() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_caller() {
            let enrichers: [([String: Any]) -> [String: Any]] = [
                { payload in
                    ko_enrich(payload)
                }
            ]
            _ = enrichers
        }
        func ko_enrich(_ data: [String: Any]) -> [String: Any] { return data }
    }
    """
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_enrich",
      returnType: "[String: Any]",
      kind: .dictionary,
      extraSchemas: [ReturnWrapTestSupport.schema("ko_e0", "Int")],
      wrapSeed: 3
    )
    let catalog = KoReturnWrapPlanCatalog.build(plans: [plan])
    let out = KoReturnWrapCallRewriter.rewrite(source: source, catalog: catalog, fileName: "KoUnit.swift")
    XCTAssertNotNil(out)
    XCTAssertTrue(out!.contains("[\"ko_v0\"] as! [String: Any]"), out!)
  }

  func testCallRewriterSkipsUnwrapOnDiscardedFunctionBodyStatement() {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_caller() {
            ko_sideEffect()
        }
        func ko_sideEffect() -> String { return "x" }
    }
    """
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_sideEffect",
      returnType: "String",
      kind: .dictionary,
      extraSchemas: [ReturnWrapTestSupport.schema("ko_e0", "Int")],
      wrapSeed: 2
    )
    let catalog = KoReturnWrapPlanCatalog.build(plans: [plan])
    let out = KoReturnWrapCallRewriter.rewrite(source: source, catalog: catalog, fileName: "KoUnit.swift")
    XCTAssertNil(out)
  }

  func testCallRewriterUnwrapsCarrierClosureImplicitReturn() {
    let carrier = KoReturnWrapCarrierPlan(
      structName: "KoRRet_TST",
      payloadProperty: "uuid",
      payloadType: "[String: Any]",
      extraProperties: []
    )
    let plan = KoReturnWrapPlan(
      method: ReturnWrapTestSupport.method("ko_state", returnType: "[String: Any]"),
      strategy: .carrier(
        carrier,
        wrapSeed: 1,
        access: KoReturnWrapAccess(suffix: ".uuid")
      )
    )
    let source = """
    import UIKit
    class KoKernel {}
    struct KoRRet_TST { var uuid: [String: Any] }
    extension KoKernel {
        func ko_caller() {
            let enrichers: [([String: Any]) -> [String: Any]] = [
                { payload in
                    ko_state(payload)
                }
            ]
            _ = enrichers
        }
        func ko_state(_ data: [String: Any]) -> KoRRet_TST { return KoRRet_TST(uuid: data) }
    }
    """
    let catalog = KoReturnWrapPlanCatalog.build(plans: [plan])
    let out = KoReturnWrapCallRewriter.rewrite(source: source, catalog: catalog, fileName: "KoUnit.swift")
    XCTAssertNotNil(out)
    XCTAssertTrue(out!.contains("ko_state(payload).uuid"), out!)
  }
}
