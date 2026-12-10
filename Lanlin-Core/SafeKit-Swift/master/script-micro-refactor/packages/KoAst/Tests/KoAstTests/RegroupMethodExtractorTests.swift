import SwiftParser
import SwiftSyntax
import XCTest
@testable import KoAst

final class RegroupMethodExtractorTests: XCTestCase {
    func testOptionalClosureParameterIsNotClosure() {
        let source = """
        final class KoRHOST_1 {
            func ko_notify(_ cb: ((String, Any?) -> Void)?) {
                cb?("x", nil)
            }
        }
        """
        guard let method = extractSingleKoMethod(from: source) else {
            XCTFail("expected ko_notify")
            return
        }
        XCTAssertEqual(method.params.count, 1)
        XCTAssertFalse(method.params[0].isClosure)
    }

    func testSkipsNonKoMethodsOutsideProtocolContext() {
        let source = """
        final class KoRHOST_2 {
            func helper() {}
            func ko_ping() {}
        }
        """
        let methods = extractAll(from: source)
        XCTAssertEqual(methods.map(\.name), ["ko_ping"])
    }

    func testExtractsProtocolRequirementFromDelegateExtension() {
        let source = """
        extension KoKernel: SKPaymentTransactionObserver {
            func paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {}
        }
        """
        let methods = extractAll(from: source)
        XCTAssertEqual(methods.count, 1)
        XCTAssertTrue(methods[0].isProtocolRequirement)
        XCTAssertEqual(methods[0].protocolName, "SKPaymentTransactionObserver")
    }

    func testNestedTypeMethodsUseContainerNameWhenNotInExtension() {
        let source = """
        final class KoRHOST_3 {
            func ko_outer() {}
        }
        """
        guard let method = extractSingleKoMethod(from: source) else {
            XCTFail("expected ko_outer")
            return
        }
        XCTAssertEqual(method.extendedType, "KoRHOST_3")
        XCTAssertFalse(method.inExtension)
    }

    func testLayer2CandidatesIgnoreProtocolHolderRequirements() {
        let source = """
        protocol KoR206_9Protocol {
            func ko_autoLogin(completion: @escaping ([String: Any]) -> Void)
        }

        final class KoR206_9: KoR206_9Protocol {
            func ko_autoLogin(completion: @escaping ([String: Any]) -> Void) {
                completion(["result": true])
            }
        }
        """
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoR206_9.swift"),
            relativePath: "KoR206_9.swift",
            text: source
        )
        let tree = Parser.parse(source: source)
        let extracted = KoRegroupMethodExtractor(file: file.relativePath).extract(tree: tree)
        let layer2Candidates = extracted.filter { method in
            guard method.name.hasPrefix("ko_") else { return false }
            if method.isProtocolRequirement { return false }
            if method.extendedType == nil { return false }
            return true
        }
        XCTAssertEqual(layer2Candidates.count, 1)
        XCTAssertEqual(layer2Candidates[0].extendedType, "KoR206_9")
        XCTAssertTrue(layer2Candidates[0].bodyText.contains("result"))
    }

    private func extractSingleKoMethod(from source: String) -> KoRegroupExtractedMethod? {
        let methods = extractAll(from: source).filter { $0.name.hasPrefix("ko_") }
        return methods.first
    }

    private func extractAll(from source: String) -> [KoRegroupExtractedMethod] {
        let tree = Parser.parse(source: source)
        return KoRegroupMethodExtractor(file: "Test.swift").extract(tree: tree)
    }
}
