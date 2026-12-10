import XCTest
@testable import KoAst

final class ReturnWrapMultiReturnTests: XCTestCase {
  private let intExtra = [ReturnWrapTestSupport.schema("ko_e0", "Int")]

  func testValueWrapRewritesAllReturnStatementsWithDistinctExtras() {
    let wrapSeed: UInt64 = 31
    let source = ReturnWrapTestSupport.wrap(
      """
      if flag {
          return "a"
      } else {
          return "b"
      }
      """,
      method: "ko_branch",
      returnClause: " -> String"
    )
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_branch",
      returnType: "String",
      kind: .array,
      extraSchemas: intExtra,
      wrapSeed: wrapSeed
    )
    let wrappedA = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "\"a\"",
      kind: .array,
      returnType: "String",
      extraSchemas: intExtra,
      wrapSeed: wrapSeed,
      atSite: 0
    )
    let wrappedB = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "\"b\"",
      kind: .array,
      returnType: "String",
      extraSchemas: intExtra,
      wrapSeed: wrapSeed,
      atSite: 1
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("return \(wrappedA)"))
    XCTAssertTrue(out.contains("return \(wrappedB)"))
    XCTAssertNotEqual(wrappedA, wrappedB)
  }

  func testValueWrapSkipsReturnInsideClosure() {
    let wrapSeed: UInt64 = 8
    let source = ReturnWrapTestSupport.wrap(
      """
      let block = {
          return "inner"
      }
      return "outer"
      """,
      method: "ko_closure_val",
      returnClause: " -> String"
    )
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_closure_val",
      returnType: "String",
      kind: .tuple,
      extraSchemas: intExtra,
      wrapSeed: wrapSeed
    )
    let wrappedOuter = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "\"outer\"",
      kind: .tuple,
      returnType: "String",
      extraSchemas: intExtra,
      wrapSeed: wrapSeed
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("return \(wrappedOuter)"))
    XCTAssertTrue(out.contains("return \"inner\""))
    XCTAssertFalse(out.contains("return (\"inner\""))
  }

  func testValueWrapImplicitReturnExpression() {
    let wrapSeed: UInt64 = 6
    let source = ReturnWrapTestSupport.wrap(
      "\"implicit\"",
      method: "ko_implicit",
      returnClause: " -> String"
    )
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_implicit",
      returnType: "String",
      kind: .array,
      extraSchemas: intExtra,
      wrapSeed: wrapSeed
    )
    let wrapped = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "\"implicit\"",
      kind: .array,
      returnType: "String",
      extraSchemas: intExtra,
      wrapSeed: wrapSeed
    )
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("return \(wrapped)"))
    XCTAssertFalse(out.contains("\"implicit\"\n"))
  }

  func testVoidFillAllBareReturnsInBranches() {
    let source = ReturnWrapTestSupport.wrap(
      """
      if flag {
          return
      } else {
          return
      }
      """,
      method: "ko_void_branch"
    )
    let out = ReturnWrapTestSupport.applyMethod(
      source: source,
      plan: ReturnWrapTestSupport.voidPlan("ko_void_branch", newReturnType: "Int", literalSeed: 13)
    )
    let expected = ReturnWrapTestSupport.expectedVoidLiterals(returnType: "Int", literalSeed: 13, count: 2)
    for literal in expected {
      XCTAssertTrue(out.contains("return \(literal)"))
    }
  }

  func testVoidIndependentLiteralPerReturnSite() {
    let source = ReturnWrapTestSupport.wrap(
      """
      if a {
          return
      } else if b {
          return
      } else {
          return
      }
      """,
      method: "ko_multi"
    )
    let seed = ReturnWrapTestSupport.voidLiteralSeedWithDistinctInts(count: 3)
    let expected = ReturnWrapTestSupport.expectedVoidLiterals(returnType: "Int", literalSeed: seed, count: 3)
    XCTAssertEqual(Set(expected).count, 3)
    let out = ReturnWrapTestSupport.applyMethod(
      source: source,
      plan: ReturnWrapTestSupport.voidPlan("ko_multi", newReturnType: "Int", literalSeed: seed)
    )
    for literal in expected {
      XCTAssertTrue(out.contains("return \(literal)"))
    }
  }

  func testVoidSkipsBareReturnInsideClosure() {
    let source = ReturnWrapTestSupport.wrap(
      """
      let block = {
          return
      }
      return
      """,
      method: "ko_closure"
    )
    let seed: UInt64 = 4
    let expected = ReturnWrapTestSupport.expectedVoidLiterals(returnType: "Int", literalSeed: seed, count: 1)
    let out = ReturnWrapTestSupport.applyMethod(
      source: source,
      plan: ReturnWrapTestSupport.voidPlan("ko_closure", newReturnType: "Int", literalSeed: seed)
    )
    let literal = expected[0]
    XCTAssertEqual(out.components(separatedBy: "return \(literal)").count - 1, 1)
    if let open = out.range(of: "let block = {"),
       let close = out[open.upperBound...].firstIndex(of: "}") {
      let closureBody = out[open.upperBound..<close]
      XCTAssertTrue(closureBody.contains("return"))
      XCTAssertFalse(closureBody.contains("return \(literal)"))
    } else {
      XCTFail("closure body not found")
    }
  }
}

final class ReturnWrapStaticTests: XCTestCase {
  func testStaticMethodWrapAndTypeCallUnwrap() {
    let source = ReturnWrapTestSupport.wrapStatic(
      "return \"static\"",
      method: "ko_static_val",
      caller: "let v = KoKernel.ko_static_val()"
    )
    let schemas = [ReturnWrapTestSupport.schema("ko_e0", "Int")]
    let wrapSeed: UInt64 = 4
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_static_val",
      returnType: "String",
      kind: .dictionary,
      extraSchemas: schemas,
      wrapSeed: wrapSeed,
      isStatic: true
    )
    let wrapped = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "\"static\"",
      kind: .dictionary,
      returnType: "String",
      extraSchemas: schemas,
      wrapSeed: wrapSeed
    )
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("static func ko_static_val() -> [String: Any]"))
    XCTAssertTrue(out.contains("return \(wrapped)"))
    XCTAssertTrue(out.contains("KoKernel.ko_static_val()[\"ko_v0\"] as! String"))
  }
}

final class ReturnWrapOptionalNonNilTests: XCTestCase {
  func testOptionalVariableReturnUsesSafeUnwrapAtCallSite() {
    let source = ReturnWrapTestSupport.wrapWithCaller(
      """
      let v: String? = "ok"
      return v
      """,
      caller: "let out = ko_value()",
      returnClause: " -> String?"
    )
    let schemas = [ReturnWrapTestSupport.schema("ko_e0", "Int")]
    let wrapSeed: UInt64 = 5
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_value",
      returnType: "String?",
      kind: .tuple,
      extraSchemas: schemas,
      wrapSeed: wrapSeed
    )
    let wrapped = ReturnWrapTestSupport.expectedCollectionWrap(
      payload: "v",
      kind: .tuple,
      returnType: "String?",
      extraSchemas: schemas,
      wrapSeed: wrapSeed
    )
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("return \(wrapped)"))
    XCTAssertTrue(out.contains("ko_value().0"))
    XCTAssertFalse(out.contains(".first!"))
  }

  func testOptionalSyntaxOptionalGeneric() {
    XCTAssertTrue(KoReturnWrapTypeAnalysis.isOptionalType("Optional<String>"))
    let suffix = KoReturnWrapLiteralFactory.accessSuffix(
      kind: .array,
      originalType: "Optional<Int>",
      extraSchemas: []
    )
    XCTAssertEqual(suffix, ".first.flatMap({ $0 })")
  }
}

final class ReturnWrapExclusionCoverageTests: XCTestCase {
  func testExcludesOverride() {
    let method = KoReturnWrapCollectedMethod(
      name: "ko_override",
      file: "KoUnit.swift",
      isStatic: false,
      hasObjcAttribute: false,
      isOverride: true,
      returnTypeText: nil
    )
    XCTAssertFalse(KoReturnWrapEligibility.canFillVoid(method))
  }

  func testExcludesClosureReturnType() {
    let method = ReturnWrapTestSupport.method("ko_cb", isVoid: false, returnType: "(String) -> Void")
    XCTAssertFalse(KoReturnWrapEligibility.canWrapValue(method))
  }

  func testExcludesEscapingReturnType() {
    let method = ReturnWrapTestSupport.method("ko_esc", isVoid: false, returnType: "@escaping () -> Void")
    XCTAssertFalse(KoReturnWrapEligibility.canWrapValue(method))
  }

  func testPlannerSkipsSetForOptionalReturnType() {
  var sawSet = false
  var sawOptional = false
  for seed in UInt64(1)..<300 {
    let methods = (0..<12).map {
      ReturnWrapTestSupport.method("ko_opt\($0)", isVoid: false, returnType: "String?")
    }
    let result = KoReturnWrapPlanner(seed: seed, config: .fallback).build(from: methods)
    for plan in result.plans {
      guard case let .collection(kind, _, _, _) = plan.strategy else { continue }
      sawOptional = true
      if kind == .set { sawSet = true }
    }
    if sawOptional && !sawSet { break }
  }
  XCTAssertTrue(sawOptional)
  XCTAssertFalse(sawSet, "optional return should not pick Set wrapper")
  }
}
