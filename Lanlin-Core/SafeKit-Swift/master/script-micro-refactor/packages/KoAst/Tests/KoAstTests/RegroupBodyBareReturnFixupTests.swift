import XCTest
@testable import KoAst

final class RegroupBodyBareReturnFixupTests: XCTestCase {
    func testRepairsBareReturnInBoolMethodBody() {
        let body = """
        guard let args = body as? [Any] else {
            return
        }
        guard args.count >= 2 else {
            return
        }
        return true
        """
        let fixed = KoRegroupBodyBareReturnFixup.repair(body: body, returnTypeText: "Bool")
        XCTAssertTrue(fixed.contains("return false"), fixed)
        XCTAssertFalse(fixed.contains("else {\n        return\n    }"), fixed)
    }

    func testSkipsBareReturnInsideClosure() {
        let body = """
        ko_set("key") { [weak self] value in
            guard let self else {
                return
            }
            self.ko_ping(value)
        }
        return false
        """
        let fixed = KoRegroupBodyBareReturnFixup.repair(body: body, returnTypeText: "Bool")
        XCTAssertTrue(fixed.contains("guard let self else {\n            return\n        }"), fixed)
        XCTAssertTrue(fixed.contains("return false"), fixed)
    }

    func testSkipsBareReturnInsideNestedLocalFunction() {
        let body = """
        func run(_ index: Int) {
            if index >= 1 {
                return
            }
            run(index + 1)
        }
        run(0)
        """
        let fixed = KoRegroupBodyBareReturnFixup.repair(body: body, returnTypeText: "String")
        XCTAssertFalse(fixed.contains("return \"\""), fixed)
        XCTAssertTrue(fixed.contains("return"), fixed)
    }

    func testVoidMethodBodyUnchanged() {
        let body = """
        guard let args = body as? [Any] else {
            return
        }
        """
        let fixed = KoRegroupBodyBareReturnFixup.repair(body: body, returnTypeText: nil)
        XCTAssertEqual(fixed, body)
    }

    func testBodyCaptureRewriter_dropsSelfOnlyGuardOnStaticMethod() {
        let source = """
        class KoRCC7_8 {
            static func ko_getStrategy(completion: @escaping ([String: Any]) -> Void) {
                ko_post { res in
                    guard let self else {
                        completion(["result": false, "msg": ""])
                        return
                    }
                    completion(["result": true, "msg": ""])
                }
            }
            func ko_post(_ body: (Any) -> Void) {}
        }
        """
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoRCC7_8.swift"),
            relativePath: "KoRCC7_8.swift",
            text: source
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoRCC7_8",
            fileName: "KoRCC7_8.swift",
            typeKind: .class,
            form: .staticMethods,
            koSingletonName: "",
            koKernelPropertyName: "",
            initParamName: "",
            koKernelHolderName: nil,
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewritten = KoRegroupBodyCaptureRewriter(sourceFile: file, classPlan: classPlan).visit(tree)
        let text = rewritten.description
        XCTAssertFalse(text.contains("guard else"), text)
        XCTAssertTrue(text.contains("completion([\"result\": true"), text)
    }

    func testBodyCaptureRewriter_hoistsIfLetHostEqualsSelfOnStaticMethod() {
        let source = """
        class KoR172_1 {
            static func ko_iapHandlePurchasedVerify(cb: ((String, Any?) -> Void)?) {
                ko_verifyReceipt { verifyOutcome in
                    if let host = self {
                        ko_handle(verifyOutcome, cb: cb)
                    }
                }
            }
            func ko_verifyReceipt(_ body: (Any) -> Void) {}
            func ko_handle(_ result: Any, cb: ((String, Any?) -> Void)?) {}
        }
        """
        let repaired = KoRegroupStaticSelfBindingRepair.repair(source: source, relativePath: "KoR172_1.swift")
        XCTAssertFalse(repaired.contains("if let host = self"), repaired)
        XCTAssertTrue(repaired.contains("ko_handle(verifyOutcome"), repaired)
    }

    func testStaticSelfBindingRepairStripsControlFlowWeakSelfEmulation() {
        let source = """
        final class KoR654_12 {
            static func ko_webOpenPurchaseBindLog(_ vc: UIViewController) {
                KoKernel.ko_shared.ko_set("iapLog") { (json: String) in
                    var _cf_key42: [String] = []
                    if self == nil {
                        _cf_key42.append("r7")
                    }
                    if _cf_key42.contains("r7") {
                        return
                    }
                    let active = self!
                    let escaped = json
                    _ = escaped
                }
            }
        }
        """
        let repaired = KoRegroupStaticSelfBindingRepair.repair(source: source, relativePath: "KoR654_12.swift")
        XCTAssertFalse(repaired.contains("self == nil"), repaired)
        XCTAssertFalse(repaired.contains("self!"), repaired)
        XCTAssertTrue(repaired.contains("let escaped = json"), repaired)
    }
}
