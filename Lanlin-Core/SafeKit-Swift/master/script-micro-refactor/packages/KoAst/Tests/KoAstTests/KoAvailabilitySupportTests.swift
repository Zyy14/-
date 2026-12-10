import SwiftParser
import SwiftSyntax
import XCTest
@testable import KoAst

final class KoAvailabilitySupportTests: XCTestCase {
    func testPreservesAvailabilityAttributeFromSource() {
        let source = """
        extension KoKernel {
            @available(iOS 14.0, *) func ko_configurationJsModern(_ config: WKWebViewConfiguration) {
                let webpagePreferences = WKWebpagePreferences()
                webpagePreferences.allowsContentJavaScript = true
            }
        }
        """
        let method = KoRegroupMethodExtractor(file: "Test.swift")
            .extract(tree: parseSource(source))
            .first { $0.name == "ko_configurationJsModern" }
        XCTAssertEqual(method?.availabilityAttributes, ["@available(iOS 14.0, *)"])
    }

    func testVoidMergeWrapsAvailabilitySensitiveBranch() {
        let plan = KoVoidMergePlan(
            insertFile: "KoUnit.swift",
            extendedType: "KoKernel",
            isStatic: true,
            mergedMethodName: "ko_mergeSummary",
            paramName: "layout",
            paramTypeText: "Bool",
            branches: [
                KoVoidMergeBranch(
                    originalMethodName: "ko_webReview",
                    sourceFile: "KoWebLogic.swift",
                    discriminatorLiteral: "false",
                    compareLiteral: "false",
                    bodyStatements: [
                        """
                        switch UIApplication.shared.connectedScenes.first as? UIWindowScene {
                            case let scene?:
                            SKStoreReviewController.requestReview(in: scene)
                            case nil:
                            break
                        }
                        """,
                    ],
                    availabilityGuard: "iOS 14.0"
                ),
            ]
        )
        let rendered = KoVoidMergeCodeGen.renderMethod(plan)
        XCTAssertTrue(rendered.contains("if #available(iOS 14.0, *)"))
        XCTAssertTrue(rendered.contains("requestReview(in: scene)"))
    }

    func testVoidMergeMergedMethodDoesNotGetMethodLevelAvailabilityWhenBranchGuarded() {
        let body = """
        if layout == true {
            ko_flag("a")
        } else if layout == false {
            if #available(iOS 14.0, *) {
                SKStoreReviewController.requestReview(in: scene)
            }
        }
        """
        XCTAssertNil(
            KoAvailabilitySupport.inferredAvailabilityGuard(bodyText: body, availabilityAttributes: [])
        )
    }

    func testWrapMethodBodyIfNeededAddsNilFallbackForOptionalReturn() {
        let body = """
        let webpagePreferences = WKWebpagePreferences()
        webpagePreferences.allowsContentJavaScript = true
        config.defaultWebpagePreferences = webpagePreferences
        return KoResponseModel()
        """
        let wrapped = KoAvailabilitySupport.wrapMethodBodyIfNeeded(
            body: body,
            availabilityAttributes: ["@available(iOS 14.0, *)"],
            returnTypeText: "KoResponseModel?"
        )
        XCTAssertTrue(wrapped.contains("if #available(iOS 14.0, *)"))
        XCTAssertTrue(wrapped.contains("else {"))
        XCTAssertTrue(wrapped.contains("return nil as KoResponseModel?"))
    }

    func testWrapMethodBodyIfNeededAddsZeroFallbackForUIntReturn() {
        let body = """
        switch UIApplication.shared.connectedScenes.first as? UIWindowScene {
            case let scene?:
            SKStoreReviewController.requestReview(in: scene)
            case nil:
            break
        }
        return 7
        """
        let wrapped = KoAvailabilitySupport.wrapMethodBodyIfNeeded(
            body: body,
            availabilityAttributes: ["@available(iOS 14.0, *)"],
            returnTypeText: "UInt"
        )
        XCTAssertTrue(wrapped.contains("else {"))
        XCTAssertTrue(wrapped.contains("return 0"))
    }

    func testWrapMethodBodyIfNeededAddsStringFallbackForStringReturn() {
        let body = """
        let webpagePreferences = WKWebpagePreferences()
        webpagePreferences.allowsContentJavaScript = true
        config.defaultWebpagePreferences = webpagePreferences
        return "CE"
        """
        let wrapped = KoAvailabilitySupport.wrapMethodBodyIfNeeded(
            body: body,
            availabilityAttributes: ["@available(iOS 14.0, *)"],
            returnTypeText: "String"
        )
        XCTAssertTrue(wrapped.contains("if #available(iOS 14.0, *)"))
        XCTAssertTrue(wrapped.contains("else {"))
        XCTAssertTrue(wrapped.contains("return \"\""))
    }

    func testAppendFallbackElseIfNeededForExistingAvailabilityGuard() {
        let body = """
        if #available(iOS 14.0, *) {
            let webpagePreferences = WKWebpagePreferences()
            webpagePreferences.allowsContentJavaScript = true
            config.defaultWebpagePreferences = webpagePreferences
            return "CE"
        }
        """
        let fixed = KoAvailabilitySupport.appendFallbackElseIfNeeded(
            body: body,
            returnTypeText: "String"
        )
        XCTAssertTrue(fixed.contains("else {"))
        XCTAssertTrue(fixed.contains("return \"\""))
    }

    private func parseSource(_ source: String) -> SourceFileSyntax {
        SwiftParser.Parser.parse(source: source)
    }
}
