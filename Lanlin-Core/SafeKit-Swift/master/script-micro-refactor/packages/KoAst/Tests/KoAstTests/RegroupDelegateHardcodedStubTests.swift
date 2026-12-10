import XCTest
@testable import KoAst

final class RegroupDelegateHardcodedStubTests: XCTestCase {
    func testDecidePolicyForNavigationActionUsesAllowStub() {
        let method = KoRegroupDelegateMethodPlan(
            protocolName: "WKNavigationDelegate",
            methodName: "webView",
            signatureText: """
            (
                _ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
            )
            """,
            sourceText: "decidePolicyFor navigationAction",
            logicMethod: nil,
            comment: "// regroup: delegate callback"
        )
        let plan = KoRegroupDelegateClassPlan(
            className: "KoRTest_901",
            fileName: "KoRTest_901.swift",
            protocols: ["WKNavigationDelegate"],
            koSingletonName: "ko_shared901",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_test_901",
            systemMethods: [method],
            imports: ["import WebKit"]
        )
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 0,
            classes: [],
            methodRouting: [
                "ko_webNavigationDidFinish": KoRegroupMethodRoute(
                    methodName: "ko_webNavigationDidFinish",
                    className: "KoRLogic",
                    accessPath: "KoRLogic.ko_live",
                    form: .singleton,
                    wrapStyle: .direct,
                    syntheticParams: [],
                    originalParams: []
                ),
            ],
            objcMethodRouting: [:],
            delegateClasses: [plan],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )

        let block = KoRegroupGenerator.generateDelegateClassBlock(plan: plan, regroupPlan: regroupPlan)

        XCTAssertTrue(block.contains("decidePolicyFor navigationAction"), block)
        XCTAssertTrue(block.contains("decisionHandler(.allow)"), block)
        XCTAssertFalse(block.contains("ko_webNavigationDidFinish"), block)
    }

    func testDecidePolicyForNavigationResponseUsesAllowStub() {
        let method = KoRegroupDelegateMethodPlan(
            protocolName: "WKNavigationDelegate",
            methodName: "webView",
            signatureText: """
            (
                _ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse,
                decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void
            )
            """,
            sourceText: "decidePolicyFor navigationResponse",
            logicMethod: nil,
            comment: nil
        )
        XCTAssertTrue(KoRegroupDelegateHardcodedStub.matches(method))
        XCTAssertEqual(
            KoRegroupDelegateHardcodedStub.bodyLines(
                signatureText: method.signatureText,
                sourceText: method.sourceText
            ),
            ["decisionHandler(.allow)"]
        )
    }

    func testDidFinishStillForwardsToNavigationLogic() {
        let method = KoRegroupDelegateMethodPlan(
            protocolName: "WKNavigationDelegate",
            methodName: "webView",
            signatureText: "(_ webView: WKWebView, didFinish navigation: WKNavigation!)",
            sourceText: "didFinish navigation",
            logicMethod: "ko_webNavigationDidFinish",
            comment: nil
        )
        XCTAssertFalse(KoRegroupDelegateHardcodedStub.matches(method))
    }

    func testProductsRequestForwardsLogicOnMainQueue() {
        let method = KoRegroupDelegateMethodPlan(
            protocolName: "SKProductsRequestDelegate",
            methodName: "productsRequest",
            signatureText: "(_ request: SKProductsRequest, didReceive response: SKProductsResponse)",
            sourceText: "productsRequest(request, didReceive: response)",
            logicMethod: "ko_iapHandleProductsResponse",
            comment: nil
        )
        let delegatePlan = KoRegroupDelegateClassPlan(
            className: "KoRProducts_900",
            fileName: "KoRProducts_900.swift",
            protocols: ["SKProductsRequestDelegate"],
            koSingletonName: "ko_shared900",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_products_900",
            systemMethods: [method],
            imports: ["import StoreKit"]
        )
        let route = KoRegroupMethodRoute(
            methodName: "ko_iapHandleProductsResponse",
            className: "KoRLogic",
            accessPath: "KoRLogic.ko_live",
            form: .singleton,
            wrapStyle: .direct,
            syntheticParams: [],
            originalParams: []
        )
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 0,
            classes: [],
            methodRouting: [route.methodName: route],
            objcMethodRouting: [:],
            delegateClasses: [delegatePlan],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )

        let block = KoRegroupGenerator.generateDelegateClassBlock(
            plan: delegatePlan,
            regroupPlan: regroupPlan
        )

        XCTAssertTrue(block.contains("DispatchQueue.main.async {"), block)
        XCTAssertTrue(block.contains("_ = KoRLogic.ko_live.ko_iapHandleProductsResponse"), block)
    }
}
