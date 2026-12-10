import XCTest
@testable import KoAst

final class ReturnWrapTypeAnalysisTests: XCTestCase {
  func testDetectsOptionalSuffix() {
    XCTAssertTrue(KoReturnWrapTypeAnalysis.isOptionalType("String?"))
    XCTAssertTrue(KoReturnWrapTypeAnalysis.isOptionalType("Optional<Int>"))
    XCTAssertFalse(KoReturnWrapTypeAnalysis.isOptionalType("String"))
  }

  func testTypedNilLiteral() {
    XCTAssertEqual(
      KoReturnWrapTypeAnalysis.typedNilLiteral(for: "String?"),
      "nil as String?"
    )
  }

  func testOptionalAccessSuffixAvoidsForceUnwrap() {
    XCTAssertEqual(
      KoReturnWrapLiteralFactory.accessSuffix(kind: .array, originalType: "String?", extraSchemas: []),
      ".first.flatMap({ $0 })"
    )
    XCTAssertEqual(
      KoReturnWrapLiteralFactory.accessSuffix(kind: .dictionary, originalType: "Int?", extraSchemas: []),
      "[\"ko_v0\"] as? Int"
    )
  }

  func testDictionaryOptionalIIFEPayloadKeepsContextualType() {
    let iife = "({ if true { return nil }; return [: ] })()"
    let expr = KoReturnWrapLiteralFactory.dictionaryAnyPayloadExpression(
      iife,
      originalType: "[String: Any]?"
    )
    XCTAssertTrue(expr.contains("as [String: Any]?"), expr)
    XCTAssertTrue(expr.hasSuffix("as Any") || expr.contains(") as Any"), expr)
  }

  func testHomogeneousArrayWrapEligibility() {
    XCTAssertTrue(KoReturnWrapTypeAnalysis.supportsHomogeneousArrayWrap("Int"))
    XCTAssertTrue(KoReturnWrapTypeAnalysis.supportsHomogeneousArrayWrap("String?"))
    XCTAssertFalse(KoReturnWrapTypeAnalysis.supportsHomogeneousArrayWrap("WKUserContentController"))
    XCTAssertFalse(KoReturnWrapTypeAnalysis.supportsHomogeneousArrayWrap("KoWebView?"))
  }

  func testSetWrapEligibility() {
    XCTAssertTrue(KoReturnWrapTypeAnalysis.supportsSetWrap("String"))
    XCTAssertFalse(KoReturnWrapTypeAnalysis.supportsSetWrap("KoResponseModel"))
    XCTAssertFalse(KoReturnWrapTypeAnalysis.supportsSetWrap("NWPathMonitor"))
  }

  func testUnreachableReturnLiteral() {
    XCTAssertNil(KoReturnWrapLiteralFactory.unreachableReturnLiteral(for: nil))
    XCTAssertEqual(KoReturnWrapLiteralFactory.unreachableReturnLiteral(for: "Bool"), "false")
    XCTAssertEqual(
      KoReturnWrapLiteralFactory.unreachableReturnLiteral(for: "(Bool, Double)"),
      "(false, 0)"
    )
    XCTAssertEqual(KoReturnWrapLiteralFactory.unreachableReturnLiteral(for: "String?"), "nil")
    XCTAssertEqual(
      KoReturnWrapLiteralFactory.unreachableReturnLiteral(for: "Set<Bool>"),
      "Set<Bool>()"
    )
  }

  func testCarrierDefaultLiteralFromSource() {
    let source = """
    struct KoRRet_5177 {
        var record: Bool
        var spare: Int = 0
        init(record: Bool) { self.record = record }
    }
    """
    XCTAssertEqual(
      KoReturnWrapLiteralFactory.carrierDefaultLiteral(structName: "KoRRet_5177", from: source),
      "KoRRet_5177(record: false)"
    )
  }
}
