import SwiftParser
import SwiftSyntax
import XCTest
@testable import KoAst

final class WrapCallSyncTests: XCTestCase {
    func testMapMappedCallWrapBundleCollectsLabeledSources() {
        let channel = KoParamSpec(
            label: "channel",
            name: "channel",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let dispatch = KoParamSpec(
            label: "dispatch",
            name: "dispatch",
            typeText: "Int",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let sourceParams = [channel, dispatch]
        let bundle = KoParamSpec(
            label: "channel",
            name: "bundle",
            typeText: "[String: Any]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_loginHudChannelDispatch",
            originalParams: sourceParams,
            params: [bundle],
            mode: .wrap(.dictionary),
            isStatic: false,
            isPriorityBatch: true,
            unwrapStatements: [],
            wrappedSourceParams: sourceParams
        ).withRecordedArgumentMapping()

        guard let call = Self.firstCall(in: """
        func ko_forward() {
            ko_loginHudChannelDispatch(channel: route, dispatch: mode)
        }
        """),
            let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }

        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            let text = rewritten.description.replacingOccurrences(of: " ", with: "")
            XCTAssertTrue(text.contains("\"channel\":route"), text)
            XCTAssertTrue(text.contains("\"dispatch\":mode"), text)
        case .failed(let failures):
            XCTFail("unexpected failures: \(failures)")
        case .unchanged:
            XCTFail("expected rewritten wrap call")
        }
    }

    func testWrapSyncUnlabeledPairDoesNotDuplicateFirstArgument() {
        let amount = KoParamSpec(
            label: "_",
            name: "amount",
            typeText: "Double",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let currency = KoParamSpec(
            label: "_",
            name: "currency",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let sourceParams = [amount, currency]
        let bundle = KoParamSpec(
            label: "amount",
            name: "bundle",
            typeText: "(Double, String)",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_trackPurchaseAj",
            originalParams: sourceParams,
            params: [bundle],
            mode: .wrap(.tuple),
            isStatic: false,
            isPriorityBatch: true,
            unwrapStatements: [],
            wrappedSourceParams: sourceParams
        )

        guard let call = Self.firstCall(in: """
        func ko_trackPurchaseFb() {
            ko_trackPurchaseAj(amount, currency)
        }
        """) else {
            XCTFail("missing call expression")
            return
        }

        let rewritten = KoParamCallArgumentBuilder.rewriteCall(call, plan: plan)
        let text = rewritten.description.replacingOccurrences(of: " ", with: "")
        XCTAssertTrue(text.contains("(amount,currency)"), text)
        XCTAssertFalse(text.contains("(amount,amount)"), text)
    }

    func testPatchRepairsFalseLiteralOnTupleBundleCall() {
        let enable = KoParamSpec(
            label: "enable",
            name: "enable",
            typeText: "Bool",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let type = KoParamSpec(
            label: "type",
            name: "type",
            typeText: "Bool",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let sourceParams = [enable, type]
        let bundle = KoParamSpec(
            label: "enable",
            name: "bundle",
            typeText: "(Bool, Bool)",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_webScriptEnableEdgePanApply",
            originalParams: sourceParams,
            params: [bundle],
            mode: .wrap(.tuple),
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: sourceParams
        )
        guard let call = Self.firstCall(in: """
        func ko_impl() {
            KoR525.ko_live.ko_webScriptEnableEdgePanApply(enable: false)
        }
        """) else {
            XCTFail("missing call")
            return
        }
        guard let patched = KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(call, plan: plan) else {
            XCTFail("expected patch")
            return
        }
        let text = patched.description.replacingOccurrences(of: " ", with: "")
            .replacingOccurrences(of: "`", with: "")
        XCTAssertTrue(text.contains("enable:(enable,type)"), text)
    }

    func testPatchRepairsIntegerLiteralOnProgressViewBundle() {
        let view = KoParamSpec(
            label: "bundle",
            name: "view",
            typeText: "KoProgressView",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let progressParam = KoParamSpec(
            label: "delegate",
            name: "progress",
            typeText: "CGFloat",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_progressViewSetProgress",
            originalParams: [view, progressParam],
            params: [view, progressParam],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        guard let call = Self.firstCall(in: """
        func ko_observe(_ w: KoWebView, _ vc: UIViewController) {
            if let progress = KoKernel.ko_shared.ko_getHost(vc, "progress") as? KoProgressView {
                KoR8FE.ko_default.ko_progressViewSetProgress(bundle: 0, delegate: 0.5)
            }
        }
        """, matching: "ko_progressViewSetProgress") else {
            XCTFail("missing call")
            return
        }
        guard let patched = KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(call, plan: plan) else {
            XCTFail("expected patch")
            return
        }
        let text = patched.description.replacingOccurrences(of: " ", with: "")
        XCTAssertTrue(text.contains("bundle:progress") || text.contains("bundle:view"), text)
        XCTAssertFalse(text.contains("bundle:0"), text)
    }

    func testPatchRepairsEnclosingEntryLabelCollisionOnDictionaryParam() {
        let code = KoParamSpec(
            label: "constraint",
            name: "code",
            typeText: "Int",
            defaultValue: "0",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let entry = KoParamSpec(
            label: "entry",
            name: "json",
            typeText: "[String: Any]?",
            defaultValue: "nil",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let clip = KoParamSpec(
            label: "clip",
            name: "msg",
            typeText: "String",
            defaultValue: "\"\"",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: [
                KoParamSpec(label: "code", name: "code", typeText: "Int", defaultValue: "0", isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
                KoParamSpec(label: "msg", name: "msg", typeText: "String", defaultValue: "\"\"", isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
                KoParamSpec(label: "json", name: "json", typeText: "[String: Any]?", defaultValue: "nil", isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            ],
            params: [code, entry, clip],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        guard let call = Self.firstCall(in: """
        static func ko_postHandleNetworkError(host error: Error, entry retries: Int, retry: @escaping () -> Void, completion: @escaping (KoResponseModel) -> Void) {
            let message = "request fail"
            KoRC0F_0.ko_shared.ko_postResult(constraint: 0, entry: retries, clip: "")
        }
        """, matching: "ko_postResult") else {
            XCTFail("missing call")
            return
        }
        guard let patched = KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(call, plan: plan) else {
            XCTFail("expected patch")
            return
        }
        let text = patched.description.replacingOccurrences(of: " ", with: "")
        XCTAssertTrue(text.contains("entry:[:]") || text.contains("entry:nil"), text)
        XCTAssertFalse(text.contains("entry:retries"), text)
    }

    func testPatchRepairsOuterKeyStringOnInnerKeyBoolParam() {
        let setting = KoParamSpec(
            label: "key",
            name: "setting",
            typeText: "Bool",
            defaultValue: "false",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let code = KoParamSpec(
            label: "code",
            name: "code",
            typeText: "Int",
            defaultValue: "0",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let msg = KoParamSpec(
            label: "msg",
            name: "msg",
            typeText: "String",
            defaultValue: "\"\"",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let json = KoParamSpec(
            label: "json",
            name: "json",
            typeText: "[String: Any]?",
            defaultValue: "nil",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: [code, msg, json],
            params: [setting, code, msg, json],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        guard let call = Self.firstCall(in: """
        func ko_postSend(url: String, key: String, params: [String: Any], retries: Int, completion: @escaping (KoResponseModel) -> Void) {
            KoKernel.ko_shared.ko_e78_4.ko_postResult(key: key, code: 0, msg: "encrypt fail", json: [:])
        }
        """, matching: "ko_postResult") else {
            XCTFail("missing call")
            return
        }
        XCTAssertFalse(KoParamCallRewriteGuard.isCompleteParameterForward(call, plan: plan))
        guard let patched = KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(call, plan: plan) else {
            XCTFail("expected patch")
            return
        }
        let text = patched.description.replacingOccurrences(of: " ", with: "")
        XCTAssertTrue(text.contains("key:false") || text.contains("key:0"), text)
        XCTAssertFalse(text.contains("key:key"), text)
    }

    func testPatchRepairsUnlabeledDictionaryOnRenamedDataBoolParam() {
        let dataParam = KoParamSpec(
            label: "_",
            name: "data",
            typeText: "[String: Any]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let isAutoRenamed = KoParamSpec(
            label: "data",
            name: "isAuto",
            typeText: "Bool",
            defaultValue: "false",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_loginHandleResponse",
            originalParams: [
                dataParam,
                KoParamSpec(
                    label: "isAuto",
                    name: "isAuto",
                    typeText: "Bool",
                    defaultValue: "false",
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [dataParam, isAutoRenamed],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        guard let legacyCall = Self.firstCall(
            in: """
            func ko_loginPerformManual() {
                KoRFF1_0.ko_shared.ko_loginHandleResponse(data, isAuto: false)
            }
            """,
            matching: "ko_loginHandleResponse"
        ) else {
            XCTFail("missing legacy call")
            return
        }
        let renamed = KoParamCallArgumentBuilder.rewriteRenamedCall(legacyCall, plan: plan)
        let renamedText = renamed.description.replacingOccurrences(of: " ", with: "")
        XCTAssertTrue(renamedText.contains("data:false") || renamedText.contains("data:true"), renamedText)
        XCTAssertFalse(renamedText.contains("isAuto:"), renamedText)

        guard let brokenCall = Self.firstCall(
            in: """
            func ko_loginPerformManual() {
                KoRFF1_0.ko_shared.ko_loginHandleResponse(data, [:])
            }
            """,
            matching: "ko_loginHandleResponse"
        ) else {
            XCTFail("missing broken call")
            return
        }
        guard let patched = KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(brokenCall, plan: plan) else {
            XCTFail("expected patch")
            return
        }
        let patchedText = patched.description.replacingOccurrences(of: " ", with: "")
        XCTAssertTrue(patchedText.contains("data:false"), patchedText)
        XCTAssertFalse(patchedText.contains(",[:]"), patchedText)
    }

    private static func firstCall(in source: String, matching methodName: String? = nil) -> FunctionCallExprSyntax? {
        final class Visitor: SyntaxVisitor {
            var call: FunctionCallExprSyntax?
            let methodName: String?

            init(methodName: String?) {
                self.methodName = methodName
                super.init(viewMode: .sourceAccurate)
            }

            override func visit(_ node: FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
                if call != nil { return .skipChildren }
                if let methodName {
                    guard node.calledExpression.description.contains(methodName) else {
                        return .skipChildren
                    }
                }
                call = node
                return .skipChildren
            }
        }
        let tree = Parser.parse(source: source)
        let visitor = Visitor(methodName: methodName)
        visitor.walk(tree)
        return visitor.call
    }
}
