import XCTest
@testable import KoAst

final class RegroupKernelTypeAliasTests: XCTestCase {
    func testCollectsKoKernelExtensionTypealiases() {
        let source = """
        import Foundation
        extension KoKernel {
            typealias KoIAPCallback = (String, Any?) -> Void
            func ko_iapStart() {}
        }
        """
        let file = KoSourceFile(url: URL(fileURLWithPath: "KoIAP.swift"), relativePath: "KoIAP.swift", text: source)
        let entries = KoRegroupKernelTypeAliasSupport.collect(from: [file])
        XCTAssertEqual(entries, [.init(name: "KoIAPCallback", typeText: "(String, Any?) -> Void")])
    }

    func testQualifyReferencesPrefixesKoKernel() {
        let input = "func f(cb: KoIAPCallback?) {}"
        let out = KoRegroupKernelTypeAliasSupport.qualifyReferences(in: input, aliasNames: ["KoIAPCallback"])
        XCTAssertTrue(out.contains("KoKernel.KoIAPCallback"))
        XCTAssertFalse(out.contains("KoKernel.KoKernel.KoIAPCallback"))
    }

    func testEnsurePreservedAppendsToKoKernelExtension() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        let kernel = dir.appendingPathComponent("KoKernel.swift")
        try "extension KoKernel {\n    func ko_ping() {}\n}\n".write(to: kernel, atomically: true, encoding: .utf8)
        try KoRegroupKernelTypeAliasSupport.ensurePreserved(
            in: dir,
            entries: [.init(name: "KoIAPCallback", typeText: "(String, Any?) -> Void")]
        )
        let text = try String(contentsOf: kernel, encoding: .utf8)
        XCTAssertTrue(text.contains("typealias KoIAPCallback = (String, Any?) -> Void"))
    }
}
