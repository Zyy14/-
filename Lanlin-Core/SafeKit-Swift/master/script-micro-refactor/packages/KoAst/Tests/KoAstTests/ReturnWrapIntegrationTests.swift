import XCTest
@testable import KoAst

final class ReturnWrapIntegrationTests: XCTestCase {
  private let fullPickConfig = KoReturnWrapTransformConfig(
    minSelectPercent: 100,
    maxSelectPercent: 100,
    valueCollectionWeight: 50,
    valueCarrierWeight: 50
  )

  private func fixtureSource() -> String {
    """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func ko_void_a() { print("a") }
        func ko_void_b() { return }
        func ko_str() -> String { return "s" }
        func ko_int() -> Int { return 1 }
        func ko_opt() -> String? { return nil }
        func ko_user() {
            let a = ko_str()
            let b = ko_int()
            _ = ko_opt()
        }
    }
    """
  }

  func testTransformPassDryRunDoesNotWrite() throws {
    let dir = try ReturnWrapTestSupport.makeTempDir()
    defer { try? FileManager.default.removeItem(at: dir) }
    let url = try ReturnWrapTestSupport.writeFixture(fixtureSource(), dir: dir)
    let original = try String(contentsOf: url, encoding: .utf8)

    let pass = ReturnWrapTransformPass(
      seed: 7,
      seedLabel: "7",
      inPlace: false,
      config: fullPickConfig
    )
    let report = try pass.run(paths: [dir])
    let after = try String(contentsOf: url, encoding: .utf8)

    XCTAssertGreaterThan(report.voidEligible, 0)
    XCTAssertGreaterThan(report.valueEligible, 0)
    XCTAssertGreaterThan(report.appliedMethods, 0)
    XCTAssertGreaterThan(report.modifiedFiles, 0)
    XCTAssertEqual(report.writtenFiles, 0)
    XCTAssertEqual(after, original)
  }

  func testTransformPassInPlaceRewritesFixture() throws {
    let dir = try ReturnWrapTestSupport.makeTempDir()
    defer { try? FileManager.default.removeItem(at: dir) }
    let url = try ReturnWrapTestSupport.writeFixture(fixtureSource(), dir: dir)

    let pass = ReturnWrapTransformPass(
      seed: 7,
      seedLabel: "7",
      inPlace: true,
      config: fullPickConfig
    )
    let report = try pass.run(paths: [dir])
    let out = try String(contentsOf: url, encoding: .utf8)

    XCTAssertGreaterThan(report.appliedMethods, 0)
    XCTAssertGreaterThan(report.writtenFiles, 0)
    XCTAssertTrue(out.contains("func ko_void_a() ->"), "void method should gain return type")
    XCTAssertTrue(
      out.contains(".first!") || out.contains(".0") || out.contains("as!") || out.contains("holder.")
        || out.contains("retWrap.") || out.contains(".flatMap"),
      "call sites should unwrap wrapped returns"
    )
  }

  func testTransformPassCollectsOnlyKoMethods() throws {
    let source = """
    import UIKit
    class KoKernel {}
    extension KoKernel {
        func plain() -> String { return "x" }
        func ko_ok() -> String { return "y" }
    }
    """
    let dir = try ReturnWrapTestSupport.makeTempDir()
    defer { try? FileManager.default.removeItem(at: dir) }
    try ReturnWrapTestSupport.writeFixture(source, dir: dir)

    let pass = ReturnWrapTransformPass(
      seed: 1,
      seedLabel: "1",
      inPlace: true,
      config: fullPickConfig
    )
    let report = try pass.run(paths: [dir])
    let out = try String(contentsOf: dir.appendingPathComponent("KoFixture.swift"), encoding: .utf8)

    XCTAssertEqual(report.valueEligible, 1)
    XCTAssertFalse(out.contains("func plain() -> [") && out.contains("func plain() -> ("))
    XCTAssertTrue(out.contains("ko_ok"))
  }
}
