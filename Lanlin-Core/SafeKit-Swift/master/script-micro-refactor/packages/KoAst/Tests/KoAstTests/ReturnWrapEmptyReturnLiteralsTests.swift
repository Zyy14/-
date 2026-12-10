import XCTest
@testable import KoAst

final class ReturnWrapEmptyReturnLiteralsTests: XCTestCase {
  func testOptionalUIViewControllerCanCreateInstance() {
    var rng = KoSeededRNG(seed: 42)
    var sawNil = false
    var sawObject = false
    for _ in 0..<40 {
      let literal = KoReturnWrapEmptyReturnLiterals.literal(for: "UIViewController?", rng: &rng)
      if literal.contains("nil as") { sawNil = true }
      if literal.contains("UIViewController()") { sawObject = true }
    }
    XCTAssertTrue(sawNil)
    XCTAssertTrue(sawObject)
  }

  func testVoidToTypedUIViewControllerObject() {
    var rng = KoSeededRNG(seed: 0)
  outer:
    for seed in UInt64(0)..<500 {
      rng = KoSeededRNG(seed: seed)
      let literal = KoReturnWrapEmptyReturnLiterals.literal(for: "UIViewController?", rng: &rng)
      guard literal == "UIViewController()" else { continue }
      let source = ReturnWrapTestSupport.wrap("return", method: "ko_void")
      let out = ReturnWrapTestSupport.applyMethod(
        source: source,
        plan: ReturnWrapTestSupport.voidPlan("ko_void", newReturnType: "UIViewController?", literalSeed: seed)
      )
      XCTAssertTrue(out.contains("return UIViewController()"))
      break outer
    }
  }

  func testCollectionWrapNilPayloadCanCreateObject() {
    var seed: UInt64 = 0
  outer:
    for candidate in UInt64(0)..<500 {
      var rng = KoSeededRNG(seed: candidate)
      let literal = KoReturnWrapEmptyReturnLiterals.literal(for: "KoKernel?", rng: &rng)
      guard literal == "KoKernel()" else { continue }
      seed = candidate
      break
    }
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_kernel",
      returnType: "KoKernel?",
      kind: .dictionary,
      extraSchemas: [ReturnWrapTestSupport.schema("ko_e0", "Int")],
      wrapSeed: seed
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_kernel() -> KoKernel? { return nil }
        func ko_use() {
            _ = ko_kernel()
        }
    }
    """
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("KoKernel()") || out.contains("nil as KoKernel?"))
    if out.contains("KoKernel()") {
      XCTAssertFalse(out.contains("nil as KoKernel?"))
    }
  }

  func testNonNilReturnKeepsOriginalValue() {
    let plan = ReturnWrapTestSupport.collectionPlan(
      name: "ko_kernel",
      returnType: "KoKernel?",
      kind: .dictionary,
      extraSchemas: [ReturnWrapTestSupport.schema("ko_e0", "Int")],
      wrapSeed: 1
    )
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_kernel() -> KoKernel? { return self }
        func ko_use() {
            _ = ko_kernel()
        }
    }
    """
    let out = ReturnWrapTestSupport.applyFull(source: source, plan: plan)
    XCTAssertTrue(out.contains("\"ko_v0\": self"))
    XCTAssertFalse(out.contains("KoKernel()"))
  }
}
