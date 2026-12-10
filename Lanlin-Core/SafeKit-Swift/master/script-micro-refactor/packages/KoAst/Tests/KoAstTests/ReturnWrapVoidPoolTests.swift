import XCTest
@testable import KoAst

final class ReturnWrapVoidPoolTests: XCTestCase {
  func testVoidTypePoolProducesBasicSystemAndInternalBranches() {
    var seenBasic = false
    var seenSystemOptional = false
    var seenInternalOptional = false
    for seed in UInt64(0)..<200 {
      var rng = KoSeededRNG(seed: seed)
      let picked = KoReturnWrapVoidTypePool.pick(rng: &rng)
      if !KoReturnWrapTypeAnalysis.isOptionalType(picked.typeText) {
        seenBasic = true
      }
      if KoReturnWrapVoidTypePool.systemOptionals.contains(picked.typeText) {
        seenSystemOptional = true
      }
      if KoReturnWrapVoidTypePool.internalOptionals.contains(picked.typeText) {
        seenInternalOptional = true
      }
    }
    XCTAssertTrue(seenBasic, "missing basic-type void branch")
    XCTAssertTrue(seenSystemOptional, "missing system-optional branch")
    XCTAssertTrue(seenInternalOptional, "missing internal-optional branch")
  }

  func testVoidToTypedBasicBoolLiteral() {
    let source = ReturnWrapTestSupport.wrap("return", method: "ko_void")
    let out = ReturnWrapTestSupport.applyMethod(
      source: source,
      plan: ReturnWrapTestSupport.voidPlan("ko_void", newReturnType: "Bool", literalSeed: 3)
    )
    let literal = ReturnWrapTestSupport.expectedVoidLiterals(returnType: "Bool", literalSeed: 3, count: 1)[0]
    XCTAssertTrue(out.contains("func ko_void() -> Bool"))
    XCTAssertTrue(out.contains("return \(literal)"))
  }

  func testVoidToTypedSystemOptionalNil() {
    let source = ReturnWrapTestSupport.wrap("return", method: "ko_void")
    let out = ReturnWrapTestSupport.applyMethod(
      source: source,
      plan: ReturnWrapTestSupport.voidPlan("ko_void", newReturnType: "String?", literalSeed: 5)
    )
    let literal = ReturnWrapTestSupport.expectedVoidLiterals(returnType: "String?", literalSeed: 5, count: 1)[0]
    XCTAssertTrue(out.contains("func ko_void() -> String?"))
    XCTAssertTrue(out.contains("return \(literal)"))
  }

  func testVoidToTypedInternalOptionalLiteral() {
    let source = ReturnWrapTestSupport.wrap("return", method: "ko_void")
    let out = ReturnWrapTestSupport.applyMethod(
      source: source,
      plan: ReturnWrapTestSupport.voidPlan("ko_void", newReturnType: "KoKernel?", literalSeed: 9)
    )
    let literal = ReturnWrapTestSupport.expectedVoidLiterals(returnType: "KoKernel?", literalSeed: 9, count: 1)[0]
    XCTAssertTrue(out.contains("func ko_void() -> KoKernel?"))
    XCTAssertTrue(out.contains("return \(literal)"))
  }
}
