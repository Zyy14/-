import XCTest
@testable import KoAst

final class RegroupDelegateReturnForwardTests: XCTestCase {
    func testTupleWrappedLogicGetsReturnAndUnwrap() {
        let delegate = KoRegroupDelegateMethodPlan(
            protocolName: "UIGestureRecognizerDelegate",
            methodName: "gestureRecognizerShouldBegin",
            signatureText: "func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool",
            sourceText: "",
            logicMethod: "ko_gestureShouldBegin",
            comment: nil
        )
        let index = KoRegroupDelegateReturnIndex(
            logicReturnTypes: ["ko_gestureShouldBegin": "(Bool, UInt)"],
            carrierPayloadByStruct: [:]
        )
        let line = KoRegroupDelegateReturnForward.forwardStatement(
            call: "KoKernel.ko_shared.ko_7f9_6.ko_gestureShouldBegin(gestureRecognizer)",
            delegateMethod: delegate,
            logicMethod: "ko_gestureShouldBegin",
            index: index
        )
        XCTAssertEqual(
            line,
            "return (KoKernel.ko_shared.ko_7f9_6.ko_gestureShouldBegin(gestureRecognizer).0)"
        )
    }

    func testVoidDelegateOmitsReturn() {
        let delegate = KoRegroupDelegateMethodPlan(
            protocolName: "SKProductsRequestDelegate",
            methodName: "productsRequest",
            signatureText: "func productsRequest(_ request: SKProductsRequest, didReceive response: SKProductsResponse)",
            sourceText: "",
            logicMethod: "ko_iapHandleProductsResponse",
            comment: nil
        )
        let index = KoRegroupDelegateReturnIndex(
            logicReturnTypes: ["ko_iapHandleProductsResponse": "Void"],
            carrierPayloadByStruct: [:]
        )
        let line = KoRegroupDelegateReturnForward.forwardStatement(
            call: "target.ko_iapHandleProductsResponse(request, response: response)",
            delegateMethod: delegate,
            logicMethod: "ko_iapHandleProductsResponse",
            index: index
        )
        XCTAssertEqual(line, "target.ko_iapHandleProductsResponse(request, response: response)")
    }

    func testMatchingReturnTypesUsePlainReturn() {
        let delegate = KoRegroupDelegateMethodPlan(
            protocolName: "Test",
            methodName: "ko_ping",
            signatureText: "func ko_ping() -> String",
            sourceText: "",
            logicMethod: "ko_ping",
            comment: nil
        )
        let index = KoRegroupDelegateReturnIndex(
            logicReturnTypes: ["ko_ping": "String"],
            carrierPayloadByStruct: [:]
        )
        let line = KoRegroupDelegateReturnForward.forwardStatement(
            call: "self.ko_ping()",
            delegateMethod: delegate,
            logicMethod: "ko_ping",
            index: index
        )
        XCTAssertEqual(line, "return self.ko_ping()")
    }
}
