import XCTest
@testable import KoAst

final class ReturnWrapSpacingTests: XCTestCase {
  func testVoidReturnInsideIfBlockKeepsNewline() {
    let source = ReturnWrapTestSupport.wrap(
      """
      if true {
          ko_navigateToMainScreen()
          return
      }
      """,
      method: "ko_handle"
    )
    let plan = ReturnWrapTestSupport.voidPlan("ko_handle", newReturnType: "Double", literalSeed: 0)
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertFalse(out.contains("ko_navigateToMainScreen()return"))
  }

  func testVoidReturnAfterExpressionStatementKeepsNewline() {
    let source = ReturnWrapTestSupport.wrap(
      """
      completion(["result": false, "msg": ""])
      return
      """,
      method: "ko_cb"
    )
    let plan = ReturnWrapTestSupport.voidPlan("ko_cb", newReturnType: "String?", literalSeed: 0)
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertFalse(out.contains("\"\")return"))
  }

  func testVoidReturnInGuardElseKeepsBraceLayout() {
    let source = ReturnWrapTestSupport.wrap(
      """
      guard false else {
          return
      }
      """,
      method: "ko_guard"
    )
    let plan = ReturnWrapTestSupport.voidPlan("ko_guard", newReturnType: "Double", literalSeed: 0)
    let out = ReturnWrapTestSupport.applyMethod(source: source, plan: plan)
    XCTAssertTrue(out.contains("else {\n") || out.contains("else {\r\n"))
    XCTAssertFalse(out.contains("else {return"))
  }
}
