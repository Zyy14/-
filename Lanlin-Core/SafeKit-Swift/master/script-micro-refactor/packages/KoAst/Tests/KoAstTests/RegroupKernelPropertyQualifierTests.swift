import XCTest
@testable import KoAst

final class RegroupKernelPropertyQualifierTests: XCTestCase {
  func testQualifiesBareCtxKeyInInequalitySequence() {
    let source = """
    class KoR1 {
        func ko_attach() {
            if ko_ctxKey != nil {
                print("ok")
            }
            _ = objc_getAssociatedObject(host, ko_ctxKey)
        }
    }
    """
    let out = KoRegroupKernelPropertyQualifier.qualify(source: source)
    XCTAssertTrue(out.contains("KoKernel.ko_shared.ko_ctxKey"), out)
    XCTAssertTrue(out.contains("objc_getAssociatedObject(host, KoKernel.ko_shared.ko_ctxKey"), out)
    XCTAssertFalse(out.contains("if ko_ctxKey"), out)
    // 防止 `ko_ctxKey!=` 被词法分析成强制解包
    XCTAssertFalse(out.contains("ko_ctxKey!="), out)
    XCTAssertFalse(out.contains("ko_ctxKey! ="), out)
    XCTAssertNotNil(out.range(of: #"ko_ctxKey\s+!="#, options: .regularExpression), out)
  }

  func testLeavesAlreadyQualifiedKernelProperty() {
    let source = """
    class KoR1 {
        func ko_attach() {
            let key = KoKernel.ko_shared.ko_ctxKey
            _ = key
        }
    }
    """
    let out = KoRegroupKernelPropertyQualifier.qualify(source: source)
    XCTAssertEqual(out.components(separatedBy: "KoKernel.ko_shared.ko_ctxKey").count - 1, 1)
  }
}
