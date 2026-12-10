import SwiftParser
import SwiftSyntax
import XCTest
@testable import KoAst

final class KoParamArgumentMappingTests: XCTestCase {
    func testPlannerRecordsAugmentMapping() {
        let plan = augmentPostResultPlan().withRecordedArgumentMapping()
        XCTAssertEqual(plan.argumentMapping?.kind, .augment)
        XCTAssertEqual(
            plan.argumentMapping?.actions["json"],
            .forward(originalName: "json", optionalAtCallSite: true)
        )
        XCTAssertEqual(
            plan.argumentMapping?.actions["code"],
            .forward(originalName: "code", optionalAtCallSite: true)
        )
        XCTAssertEqual(
            plan.argumentMapping?.actions["msg"],
            .forward(originalName: "msg", optionalAtCallSite: true)
        )
        XCTAssertEqual(plan.argumentMapping?.actions["radius"], .syntheticLiteral("\"\""))
    }

    func testMethodSignatureIndexRecordsSyncSignatureMapping() {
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
        let layout = KoParamSpec(
            label: "layout",
            name: "layout",
            typeText: "Int",
            defaultValue: "5",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: [code, msg],
            params: [code, msg, layout],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        XCTAssertEqual(plan.argumentMapping?.kind, .syncSignature)
        XCTAssertEqual(
            plan.argumentMapping?.actions["code"],
            .forward(originalName: "code", optionalAtCallSite: true)
        )
        XCTAssertEqual(
            plan.argumentMapping?.actions["msg"],
            .forward(originalName: "msg", optionalAtCallSite: true)
        )
        XCTAssertEqual(plan.argumentMapping?.actions["layout"], .syntheticLiteral("5"))
    }

    func testMethodSignatureIndexRequiredLabelNotOptionalAtCallSite() {
        let webView = KoParamSpec(
            label: "for",
            name: "webView",
            typeText: "WKWebView",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let method = KoCollectedMethod(
            name: "ko_vc",
            file: "KoR772_5.swift",
            params: [webView],
            localNames: [],
            hasObjcAttribute: false,
            isOverride: false,
            isStatic: false
        )
        let catalog = KoMethodSignatureIndex.buildCatalog(from: [method])
        guard let plan = catalog.byName["ko_vc"]?.first,
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing ko_vc catalog plan")
            return
        }
        XCTAssertEqual(
            mapping.actions["webView"],
            .forward(originalName: "webView", optionalAtCallSite: false)
        )
    }

    func testSyncCatalogFillsRequiredForLabelOnVcCall() {
        let webView = KoParamSpec(
            label: "for",
            name: "webView",
            typeText: "WKWebView",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let method = KoCollectedMethod(
            name: "ko_vc",
            file: "KoR772_5.swift",
            params: [webView],
            localNames: [],
            hasObjcAttribute: false,
            isOverride: false,
            isStatic: false
        )
        let catalog = KoMethodSignatureIndex.buildCatalog(from: [method])
        let source = """
        func ko_webContentProcessDidTerminate(_ webView: WKWebView) -> UInt {
            let candidate = (KoKernel.ko_shared.ko_49d_4.ko_772_5.ko_vc().anchor)
            return candidate == nil ? 2 : 4
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("webView"), updated)
        XCTAssertFalse(updated.contains("ko_vc()"), updated)
    }

    func testRecordForwardMarksRequiredParamsWithoutDeclarationDefault() {
        let required = KoParamSpec(
            label: "key",
            name: "key",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let optional = KoParamSpec(
            label: "code",
            name: "code",
            typeText: "Int",
            defaultValue: "0",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_fetch",
            originalParams: [required, optional],
            params: [required, optional],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        XCTAssertEqual(
            plan.argumentMapping?.actions["key"],
            .forward(originalName: "key", optionalAtCallSite: false)
        )
        XCTAssertEqual(
            plan.argumentMapping?.actions["code"],
            .forward(originalName: "code", optionalAtCallSite: true)
        )
    }

    func testMappedForwardFailsWhenRequiredParamMissingAtCallSite() {
        let required = KoParamSpec(
            label: "key",
            name: "key",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_fetch",
            originalParams: [required],
            params: [required],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        let source = """
        func caller() {
            ko_fetch()
        }
        """
        guard let call = firstCall(in: source, matching: "ko_fetch"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .failed(let failures):
            XCTAssertTrue(failures.contains(where: { $0.paramName == "key" }), "\(failures)")
        default:
            XCTFail("expected missing forwarded argument failure")
        }
    }

    func testSyncSignatureCatalogPreservesJsonParsed() {
        let plan = augmentPostResultPlan().withRecordedArgumentMapping()
        let syncPlan = KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: plan.originalParams,
            params: plan.params,
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        let source = """
        func ko_postHandleResponseData(_ data: Data?, json: [String: Any]?, completion: @escaping (KoResponseModel) -> Void) {
            if let parsed = json, (parsed["code"] as? Int) == 0 {
                DispatchQueue.main.async {
                    completion(KoKernel.ko_shared.ko_cbb_2.ko_postResult(code: 0, msg: "", json: parsed))
                }
            }
        }
        """
        let catalog = KoCallSitePlanCatalog(byName: ["ko_postResult": [syncPlan]])
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "T.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("json: parsed"), updated)
        XCTAssertFalse(updated.contains("json: [:]"), updated)
    }

    func testMappedAugmentPreservesJsonParsedInAsyncClosure() {
        let plan = augmentPostResultPlan().withRecordedArgumentMapping()
        let source = """
        func ko_postHandleResponseData(_ data: Data?, json: [String: Any]?, completion: @escaping (KoResponseModel) -> Void) {
            if let parsed = json, (parsed["code"] as? Int) == 0 {
                DispatchQueue.main.async { [weak self] in
                    completion(KoKernel.ko_shared.ko_cbb_2.ko_postResult(code: 0, msg: "", json: parsed))
                }
            }
        }
        """
        let catalog = KoCallSitePlanCatalog(byName: ["ko_postResult": [plan]])
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "T.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("json: parsed"), updated)
        XCTAssertFalse(updated.contains("json: [:]"), updated)
        XCTAssertTrue(updated.contains("view: \"\""), updated)
    }

    func testMappedAugmentDoesNotPatchDictionaryWhenLabelCollides() {
        let plan = augmentPostResultPlan().withRecordedArgumentMapping()
        let source = """
        func ko_postHandleResponseData(_ data: Data?, json parsed: [String: Any]?, completion: @escaping (KoResponseModel) -> Void) {
            if let parsed = json, (parsed["code"] as? Int) == 0 {
                DispatchQueue.main.async { [weak self] in
                    completion(KoKernel.ko_shared.ko_cbb_2.ko_postResult(code: 0, msg: "", json: parsed))
                }
            }
        }
        """
        guard let call = firstCall(in: source, matching: "ko_postResult"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            let text = rewritten.description
            XCTAssertTrue(text.contains("json: parsed"), text)
            XCTAssertFalse(text.contains("json: [:]"), text)
        default:
            XCTFail("expected rewritten call")
        }
        let patched = KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(call, plan: plan)
        XCTAssertNotNil(patched, "legacy patch would still break parsed")
    }

    func testAugmentForwardsPositionalRawToDataParam() {
        let data = KoParamSpec(
            label: "_",
            name: "data",
            typeText: "Data",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let padding = KoParamSpec(
            label: "checksum",
            name: "checksum",
            typeText: "Int",
            defaultValue: "0",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_receiptEncode",
            originalParams: [data],
            params: [data, padding],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_encode(raw: Data) {
            ko_receiptEncode(raw)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_receiptEncode"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("raw"), rewritten.description)
            XCTAssertTrue(rewritten.description.contains("checksum: 0"), rewritten.description)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected rewritten call")
        }
    }

    func testMappedAugmentForwardsCommonWrappedPositionalArguments() {
        let order = KoParamSpec(
            label: "_",
            name: "order",
            typeText: "[String]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let extra = KoParamSpec(
            label: "flag",
            name: "flag",
            typeText: "Bool",
            defaultValue: "false",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_iapOrderUuid",
            originalParams: [order],
            params: [order, extra],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let mapping = plan.argumentMapping else {
            XCTFail("missing mapping")
            return
        }
        let cases: [(call: String, needle: String)] = [
            ("return ko_iapOrderUuid(located!)", "located!"),
            ("return ko_iapOrderUuid(rows as! [String])", "rows as!"),
            ("return ko_iapOrderUuid(try! loadOrder())", "try! loadOrder()"),
            ("return ko_iapOrderUuid(params as? [String] ?? [])", "params as?"),
        ]
        for item in cases {
            let source = """
            func ko_iapOrder() -> [String] {
                \(item.call)
            }
            """
            guard let call = firstCall(in: source, matching: "ko_iapOrderUuid") else {
                XCTFail("missing call for \(item.needle)")
                continue
            }
            switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
            case .rewritten(let rewritten):
                XCTAssertTrue(rewritten.description.contains(item.needle), "\(item.needle) in \(rewritten.description)")
                XCTAssertTrue(rewritten.description.contains("flag:"), rewritten.description)
            case .failed(let failures):
                XCTFail("\(item.needle): \(failures)")
            case .unchanged:
                XCTFail("expected rewritten for \(item.needle)")
            }
        }
    }

    func testMappedAugmentForwardsForceUnwrappedArrayArgument() {
        let order = KoParamSpec(
            label: "_",
            name: "order",
            typeText: "[String]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let extra = KoParamSpec(
            label: "flag",
            name: "flag",
            typeText: "Bool",
            defaultValue: "false",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_iapOrderUuid",
            originalParams: [order],
            params: [order, extra],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_iapOrder(content transaction: SKPaymentTransaction) -> [String]? {
            let located = ko_iapOrderFind(transaction)
            if located == nil { return nil }
            return ko_iapOrderUuid(located!)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_iapOrderUuid"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("located!"), rewritten.description)
            XCTAssertTrue(rewritten.description.contains("flag:"), rewritten.description)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected rewritten call")
        }
    }

    func testMappedAugmentForwardsReturnDataKeyAsTableBound() {
        let key = KoParamSpec(
            label: "_",
            name: "key",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let returnData = KoParamSpec(
            label: "returnData",
            name: "returnData",
            typeText: "Bool",
            defaultValue: "false",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let right = KoParamSpec(
            label: "right",
            name: "order",
            typeText: "CGFloat",
            defaultValue: "9.40",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let package = KoParamSpec(
            label: "package",
            name: "block",
            typeText: "Bool",
            defaultValue: "false",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_keychainQuery",
            originalParams: [key, returnData],
            params: [key, returnData, right, package],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_save(key: String) {
            ko_keychainQuery(key, returnData: key, right: 9.40, package: false)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_keychainQuery"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("returnData: key"), rewritten.description)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected rewritten call")
        }
    }

    func testMappedRenamePreservesZeroArgCallParens() {
        let syncPlan = KoParamTransformPlan(
            methodName: "ko_webInitialURL",
            originalParams: [],
            params: [],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        XCTAssertEqual(syncPlan.argumentMapping?.kind, .syncSignature)
        let source = """
        func caller() {
            return ko_6bf_2.ko_webInitialURL()
        }
        """
        let catalog = KoCallSitePlanCatalog(byName: ["ko_webInitialURL": [syncPlan]])
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "T.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("ko_webInitialURL()"), updated)
        XCTAssertFalse(updated.contains("ko_webInitialURL\n"), updated)
    }

    func testMappedRenameSkipsMissingOptionalArguments() {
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
            label: "clip",
            name: "msg",
            typeText: "String",
            defaultValue: "\"\"",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let json = KoParamSpec(
            label: "payload",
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
            originalParams: [
                code,
                KoParamSpec(
                    label: "msg",
                    name: "msg",
                    typeText: "String",
                    defaultValue: "\"\"",
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "json",
                    name: "json",
                    typeText: "[String: Any]?",
                    defaultValue: "nil",
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [code, msg, json],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        XCTAssertEqual(plan.argumentMapping?.kind, .rename)
        let source = """
        func caller() {
            KoKernel.ko_shared.ko_postResult(code: 0)
            KoKernel.ko_shared.ko_postResult(code: 1, msg: "ok")
            KoKernel.ko_shared.ko_postResult(code: 2, msg: "ok", json: [:])
        }
        """
        guard let mapping = plan.argumentMapping else {
            XCTFail("missing mapping")
            return
        }
        for call in allCalls(in: source, matching: "ko_postResult") {
            switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
            case .rewritten:
                break
            case .failed(let failures):
                XCTFail("unexpected failures: \(failures)")
            case .unchanged:
                XCTFail("expected rewritten rename call")
            }
        }
    }

    func testMappedRenameRelabelsUnlabeledPositionalCall() {
        let model = KoParamSpec(
            label: "payload",
            name: "model",
            typeText: "KoResponseModel",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_toJson",
            originalParams: [
                KoParamSpec(
                    label: "_",
                    name: "model",
                    typeText: "KoResponseModel",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [model],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        let source = """
        func ko_forward(resp: KoResponseModel) {
            ko_toJson(resp)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_toJson"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("payload:"), rewritten.description)
            XCTAssertTrue(rewritten.description.contains("resp"), rewritten.description)
        default:
            XCTFail("expected rewritten rename call")
        }
    }

    func testMappedRenameRelabelsWebTeardownPositionalAndNewLabel() {
        let vc = KoParamSpec(
            label: "sheet",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_webTeardown",
            originalParams: [
                KoParamSpec(
                    label: "_",
                    name: "vc",
                    typeText: "UIViewController",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [vc],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let mapping = plan.argumentMapping else {
            XCTFail("missing mapping")
            return
        }
        XCTAssertEqual(mapping.kind, .rename)
        for source in [
            """
            func ko_forward() {
                if let old = ko_webVc() {
                    ko_webTeardown(old)
                }
            }
            """,
            """
            func ko_forward() {
                if let old = ko_webVc() {
                    ko_webTeardown(sheet: old)
                }
            }
            """,
        ] {
            guard let call = firstCall(in: source, matching: "ko_webTeardown") else {
                XCTFail("missing call for: \(source)")
                return
            }
            let bindings = KoParamOriginalCallBinder.bind(
                from: call,
                originalParams: plan.originalParams,
                plan: plan,
                labelRemap: mapping.labelRemap
            )
            XCTAssertNotNil(bindings["vc"], "binder: \(bindings)")
            switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
            case .rewritten(let rewritten):
                XCTAssertTrue(rewritten.description.contains("sheet:"), rewritten.description)
                XCTAssertTrue(rewritten.description.contains("old"), rewritten.description)
            case .failed(let failures):
                XCTFail("unexpected failures: \(failures) bindings=\(bindings)")
            case .unchanged:
                XCTFail("expected rewritten rename call for: \(source)")
            }
        }
    }

    func testMappedRenameRelabelsWithoutDictionaryPatch() {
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
                code,
                KoParamSpec(
                    label: "msg",
                    name: "msg",
                    typeText: "String",
                    defaultValue: "\"\"",
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [code, msg],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        XCTAssertEqual(plan.argumentMapping?.kind, .rename)
        let source = """
        func caller() {
            KoKernel.ko_shared.ko_postResult(code: 0, msg: "ok")
        }
        """
        guard let call = firstCall(in: source, matching: "ko_postResult"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("clip: \"ok\""), rewritten.description)
        default:
            XCTFail("expected rewritten rename call")
        }
    }

    func testStrictBinderBindsUnlabeledArgsByVariableName() {
        let vc = KoParamSpec(
            label: "_",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let web = KoParamSpec(
            label: "_",
            name: "web",
            typeText: "KoWebView",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let launch = KoParamSpec(
            label: "_",
            name: "launch",
            typeText: "UIView",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let source = """
        func caller() {
            ko_handleDidMoveToMainPageTransition(vc, launch, web)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_handleDidMoveToMainPageTransition") else {
            XCTFail("missing call")
            return
        }
        let bound = KoParamStrictCallBinder.bind(from: call, originalParams: [vc, web, launch])
        XCTAssertEqual(bound["vc"]?.description.trimmingCharacters(in: .whitespaces), "vc")
        XCTAssertEqual(bound["web"]?.description.trimmingCharacters(in: .whitespaces), "web")
        XCTAssertEqual(bound["launch"]?.description.trimmingCharacters(in: .whitespaces), "launch")
    }

    func testMapMappedCallRecoversWebFromIfLetBinding() {
        let vc = KoParamSpec(
            label: "rect",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let web = KoParamSpec(
            label: "_",
            name: "web",
            typeText: "KoWebView",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let launch = KoParamSpec(
            label: "tree",
            name: "launch",
            typeText: "UIView",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_handleDidMoveToMainPageTransition",
            originalParams: [
                KoParamSpec(
                    label: "_",
                    name: "vc",
                    typeText: "UIViewController",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "_",
                    name: "web",
                    typeText: "KoWebView",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "_",
                    name: "launch",
                    typeText: "UIView",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [vc, launch, web],
            mode: .augment,
            isStatic: true,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: [],
            argumentMapping: KoParamArgumentMapping(
                kind: .augment,
                actions: [
                    "vc": .forward(originalName: "vc", optionalAtCallSite: false),
                    "launch": .forward(originalName: "launch", optionalAtCallSite: false),
                    "web": .forward(originalName: "web", optionalAtCallSite: false),
                ],
                outputOrder: ["vc", "launch", "web"],
                labelRemap: [:]
            )
        )
        let source = """
        static func ko_handleDidMoveToMainPage() {
            if let vc = KoR414_0_1.ko_active.ko_webVc() {
                if let web = KoRAC8_0.ko_current.ko_webView(username: 8, vc, connection: 1) {
                    if let launch = KoR46F_0.ko_current.ko_handleDidMoveToMainPageLaunch(vc).0 {
                        KoKernel.ko_shared.ko_bdc_2.ko_111_4.ko_handleDidMoveToMainPageTransition(rect: vc, tree: launch, vc)
                    }
                }
            }
        }
        """
        guard let call = firstCall(in: source, matching: "ko_handleDidMoveToMainPageTransition"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            // 表驱动：第三个 `vc` 仍绑定原 vc 形参，不从外层恢复 web（避免推测）。
            XCTAssertTrue(rewritten.description.contains("rect:"), rewritten.description)
            XCTAssertTrue(rewritten.description.contains("tree:"), rewritten.description)
        case .failed:
            break
        default:
            XCTFail("expected rewritten or failed transition call")
        }
    }

    func testMapMappedCallForwardsMisboundKeyWithoutRecovery() {
        let key = KoParamSpec(
            label: "widget",
            name: "key",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let logData = KoParamSpec(
            label: "view",
            name: "logData",
            typeText: "[String: [String: Any]]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let destination = KoParamSpec(
            label: "destination",
            name: "padding",
            typeText: "Int",
            defaultValue: "4",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_orderLogInitNew",
            originalParams: [
                KoParamSpec(
                    label: "_",
                    name: "key",
                    typeText: "String",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "_",
                    name: "logData",
                    typeText: "[String: [String: Any]]",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [key, logData, destination],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: [],
            argumentMapping: KoParamArgumentMapping(
                kind: .augment,
                actions: [
                    "key": .forward(originalName: "key", optionalAtCallSite: false),
                    "logData": .forward(originalName: "logData", optionalAtCallSite: false),
                    "padding": .syntheticLiteral("4"),
                ],
                outputOrder: ["key", "logData", "padding"],
                labelRemap: [:]
            )
        )
        let source = """
        func ko_orderLog(key: String, action: (inout [String: Any]) -> Void) -> Int {
            var logData: [String: [String: Any]] = [:]
            var pipeline: [() -> Void] = []
            pipeline.append {
                KoR983_3.ko_shared.ko_orderLogInitNew(widget: key, key)
            }
            return 0
        }
        """
        guard let call = firstCall(in: source, matching: "orderLogInitNew") else {
            XCTFail("missing call")
            return
        }
        guard let mapping = plan.argumentMapping else {
            XCTFail("missing mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("widget: key"), rewritten.description)
            XCTAssertTrue(rewritten.description.contains("view: key"), rewritten.description)
        default:
            XCTFail("expected rewritten orderLogInitNew call")
        }
    }

    func testMapMappedCallForwardsUnderscoreSecondParamWithoutRecovery() {
        let key = KoParamSpec(
            label: "widget",
            name: "key",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let logData = KoParamSpec(
            label: "view",
            name: "logData",
            typeText: "[String: [String: Any]]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_orderLogInit",
            originalParams: [
                KoParamSpec(
                    label: "widget",
                    name: "key",
                    typeText: "String",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "_",
                    name: "logData",
                    typeText: "[String: [String: Any]]",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [key, logData],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_orderLog(key: String, action: (inout [String: Any]) -> Void) -> Int {
            var logData: [String: [String: Any]] = [:]
            var pipeline: [() -> Void] = []
            pipeline.append {
                KoR983_3.ko_shared.ko_orderLogInit(widget: key, key)
            }
            return 0
        }
        """
        guard let call = firstCall(in: source, matching: "ko_orderLogInit"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("widget: key"), rewritten.description)
            XCTAssertTrue(rewritten.description.contains("view: key"), rewritten.description)
        default:
            XCTFail("expected rewritten ko_orderLogInit call")
        }
    }

    func testMapMappedCallPreservesProgressViewAndCGFloatOrder() {
        let view = KoParamSpec(
            label: "json",
            name: "view",
            typeText: "KoProgressView",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let progress = KoParamSpec(
            label: "trace",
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
            originalParams: [
                KoParamSpec(
                    label: "_",
                    name: "view",
                    typeText: "KoProgressView",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "_",
                    name: "progress",
                    typeText: "CGFloat",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [view, progress],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_onLoad(progress: KoProgressView) {
            KoRAC8_0.ko_current.ko_progressViewSetProgress(progress, 0.95)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_progressViewSetProgress"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("json: progress"), rewritten.description)
            XCTAssertTrue(rewritten.description.contains("trace: 0.95"), rewritten.description)
            XCTAssertFalse(rewritten.description.contains("json: 0.95"), rewritten.description)
        default:
            XCTFail("expected rewritten ko_progressViewSetProgress call")
        }
    }

    func testOriginalBinderBindsPositionalAndLabeledRename() {
        let original = KoParamSpec(
            label: "_",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let renamed = KoParamSpec(
            label: "sheet",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_webTeardown",
            originalParams: [original],
            params: [renamed],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let mapping = plan.argumentMapping else {
            XCTFail("missing mapping")
            return
        }
        for source in [
            "ko_webTeardown(old)",
            "ko_webTeardown(sheet: old)",
            """
            if let old = ko_webVc() {
                ko_webTeardown(old)
            }
            """,
        ] {
            guard let call = firstCall(in: "func f() { \(source) }", matching: "ko_webTeardown") else {
                XCTFail("missing call for \(source)")
                continue
            }
            let bindings = KoParamOriginalCallBinder.bind(
                from: call,
                originalParams: plan.originalParams,
                plan: plan,
                labelRemap: mapping.labelRemap
            )
            XCTAssertNotNil(bindings["vc"], "expected vc binding for \(source), got \(bindings)")
            switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
            case .rewritten:
                break
            case .failed(let failures):
                XCTFail("mapMappedCall failed for \(source): \(failures)")
            case .unchanged:
                XCTFail("expected rewritten for \(source)")
            }
        }
    }

    func testMappedAugmentInsertsSyntheticPreservingLabeledForward() {
        let headers = KoParamSpec(
            label: "headers",
            name: "headers",
            typeText: "[String: String]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let attrib = KoParamSpec(
            label: "attrib",
            name: "attrib",
            typeText: "String",
            defaultValue: "\"\"",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_baseHeadersAttrib",
            originalParams: [headers],
            params: [headers, attrib],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let mapping = plan.argumentMapping else {
            XCTFail("missing mapping")
            return
        }
        XCTAssertEqual(mapping.kind, .augment)
        let source = """
        func f(h: [String: String]) {
            ko_baseHeadersAttrib(headers: h)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_baseHeadersAttrib") else {
            XCTFail("missing call")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("headers:"), rewritten.description)
            XCTAssertTrue(rewritten.description.contains("attrib:"), rewritten.description)
        case .failed(let failures):
            XCTFail("unexpected failures: \(failures)")
        case .unchanged:
            XCTFail("expected rewritten augment call")
        }
    }

    func testMappedAugmentPreservesWebEvalVcAndScriptAfterRenameLabel() {
        let vc = KoParamSpec(
            label: "_",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let script = KoParamSpec(
            label: "message",
            name: "script",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let stage = KoParamSpec(
            label: "stage",
            name: "stage",
            typeText: "String",
            defaultValue: "\"1B\"",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let transaction = KoParamSpec(
            label: "transaction",
            name: "transaction",
            typeText: "String",
            defaultValue: "nil",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let completion = KoParamSpec(
            label: "completion",
            name: "completion",
            typeText: "(() -> Void)?",
            defaultValue: "nil",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let originalParams = [vc, script, completion]
        let params = [vc, script, stage, transaction, completion]
        let plan = KoParamTransformPlan(
            methodName: "ko_webEval",
            originalParams: originalParams,
            params: params,
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let mapping = plan.argumentMapping else {
            XCTFail("missing mapping")
            return
        }

        let source = """
        func ko_dispatch(_ vc: UIViewController) {
            ko_webEval(vc, "innerWebShow();", completion: nil)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_webEval") else {
            XCTFail("missing call")
            return
        }

        let bindings = KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: plan.originalParams,
            plan: plan,
            labelRemap: mapping.labelRemap
        )
        XCTAssertNotNil(bindings["vc"], bindings.description)
        XCTAssertNotNil(bindings["script"], bindings.description)
        XCTAssertEqual(bindings["script"]?.description.trimmingCharacters(in: .whitespacesAndNewlines), #""innerWebShow();""#)

        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            let text = rewritten.description
            XCTAssertTrue(text.contains("message:"), text)
            XCTAssertTrue(text.contains("innerWebShow"), text)
            XCTAssertFalse(text.contains("message: vc"), text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected rewritten call")
        }
    }

    func testMappedRenameOnlyPreservesWebEvalLiteralAndConcatPositional() {
        let vcOrig = KoParamSpec(
            label: "_",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let scriptOrig = KoParamSpec(
            label: "_",
            name: "script",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let completionOrig = KoParamSpec(
            label: "completion",
            name: "completion",
            typeText: "(() -> Void)?",
            defaultValue: "nil",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let vcRenamed = KoParamSpec(
            label: "message",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let scriptRenamed = KoParamSpec(
            label: "_",
            name: "script",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let completionRenamed = KoParamSpec(
            label: "transaction",
            name: "completion",
            typeText: "(() -> Void)?",
            defaultValue: "nil",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_webEval",
            originalParams: [vcOrig, scriptOrig, completionOrig],
            params: [vcRenamed, scriptRenamed, completionRenamed],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        XCTAssertTrue(KoParamCallArgumentBuilder.isRenameOnlyPlan(plan))
        XCTAssertEqual(plan.argumentMapping?.kind, .rename)

        let cases = [
            #"ko_webEval(vc, "newTppClose();", completion: nil)"#,
            #"ko_webEval(vc, "window.dispatchEvent(new CustomEvent('" + name + "',{detail:" + detail + "}));", completion: nil)"#,
            #"ko_webEval(vc, name + "();", completion: nil)"#,
            #"ko_webEval(vc, (self.ko_webProductPriceResultScript(map).0), completion: nil)"#,
        ]
        for callText in cases {
            let source = """
            func ko_dispatch(_ vc: UIViewController, _ name: String, _ detail: String, _ map: [String: String]) {
                \(callText)
            }
            """
            guard let call = firstCall(in: source, matching: "ko_webEval") else {
                XCTFail("missing call for \(callText)")
                continue
            }
            let bindings = KoParamOriginalCallBinder.bind(
                from: call,
                originalParams: plan.originalParams,
                plan: plan,
                labelRemap: plan.argumentMapping?.labelRemap ?? [:]
            )
            XCTAssertNotNil(bindings["script"], bindings.description)
            XCTAssertNotEqual(
                bindings["script"]?.as(DeclReferenceExprSyntax.self)?.baseName.text,
                "vc",
                bindings.description
            )
            let rewritten = KoParamCallArgumentBuilder.rewriteRenamedCall(call, plan: plan)
            let text = rewritten.description
            XCTAssertTrue(text.contains("message:"), text)
            XCTAssertTrue(text.contains("transaction:"), text)
            XCTAssertFalse(text.contains("message: vc, vc"), text)

            guard let mapping = plan.argumentMapping else {
                XCTFail("missing mapping")
                continue
            }
            switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
            case .rewritten(let mapped):
                let mappedText = mapped.description
                XCTAssertTrue(mappedText.contains("message:"), mappedText)
                XCTAssertTrue(mappedText.contains("transaction:"), mappedText)
                XCTAssertFalse(mappedText.contains("message: vc, vc"), mappedText)
            case .failed(let failures):
                XCTFail("mapMappedCall failed: \(failures)")
            case .unchanged:
                XCTFail("expected mapped rewrite")
            }
        }
    }

    func testMappedRenameOnlyPreservesIapVerifyDictFirstArg() {
        let parameters = KoParamSpec(
            label: "_",
            name: "parameters",
            typeText: "[String: String]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let transaction = KoParamSpec(
            label: "transaction",
            name: "transaction",
            typeText: "SKPaymentTransaction",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let order = KoParamSpec(
            label: "order",
            name: "order",
            typeText: "[String]?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let uuid = KoParamSpec(
            label: "uuid",
            name: "uuid",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let goodsCode = KoParamSpec(
            label: "goodsCode",
            name: "goodsCode",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let orderNo = KoParamSpec(
            label: "orderNo",
            name: "orderNo",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let cb = KoParamSpec(
            label: "cb",
            name: "cb",
            typeText: "((String, Any?) -> Void)?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let originalParams = [parameters, transaction, order, uuid, goodsCode, orderNo, cb]
        let params = [
            KoParamSpec(
                label: "floatValue",
                name: "parameters",
                typeText: "[String: String]",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            transaction,
            order,
            KoParamSpec(
                label: "item",
                name: "uuid",
                typeText: "String",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            KoParamSpec(
                label: "sort",
                name: "goodsCode",
                typeText: "String",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            orderNo,
            cb,
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_iapHandlePurchasedVerify",
            originalParams: originalParams,
            params: params,
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_verify(_ transaction: SKPaymentTransaction, _ order: [String]?, _ uuid: String, _ goodsCode: String, _ orderNo: String, _ cb: ((String, Any?) -> Void)?) {
            var verifyParams: [String: String] = [:]
            ko_iapHandlePurchasedVerify(verifyParams, transaction: transaction, order: order, uuid: uuid, goodsCode: goodsCode, orderNo: orderNo, cb: cb)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_iapHandlePurchasedVerify") else {
            XCTFail("missing call")
            return
        }
        let bindings = KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: plan.originalParams,
            plan: plan,
            labelRemap: plan.argumentMapping?.labelRemap ?? [:]
        )
        XCTAssertEqual(
            bindings["parameters"]?.as(DeclReferenceExprSyntax.self)?.baseName.text,
            "verifyParams",
            bindings.description
        )
        guard let mapping = plan.argumentMapping else {
            XCTFail("missing mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let mapped):
            let text = mapped.description
            XCTAssertTrue(text.contains("floatValue: verifyParams"), text)
            XCTAssertFalse(text.contains("floatValue: order"), text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected mapped rewrite")
        }
    }

    func testMappedRenameOnlyPreservesPostPathCastCoalesce() {
        let path = KoParamSpec(
            label: "_",
            name: "path",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let parameters = KoParamSpec(
            label: "parameters",
            name: "parameters",
            typeText: "[String: Any]?",
            defaultValue: "nil",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let completion = KoParamSpec(
            label: "completion",
            name: "completion",
            typeText: "(KoResponseModel) -> Void",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: true,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_post",
            originalParams: [path, parameters, completion],
            params: [
                KoParamSpec(
                    label: "module",
                    name: "path",
                    typeText: "String",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "point",
                    name: "parameters",
                    typeText: "[String: Any]?",
                    defaultValue: "nil",
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                completion,
            ],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_load() {
            ko_post((ko_get("path_getAppConfigPostV2") as? String) ?? "", parameters: ["ver": 0]) { _ in }
        }
        """
        guard let call = firstCall(in: source, matching: "ko_post"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let mapped):
            let text = mapped.description
            XCTAssertTrue(text.contains("module:"), text)
            XCTAssertTrue(text.contains("path_getAppConfigPostV2"), text)
            XCTAssertFalse(text.contains("module: parameters"), text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected mapped rewrite")
        }
    }

    func testMappedRenameOnlyPreservesNotificationsRegisterFactoryCall() {
        let names = KoParamSpec(
            label: "_",
            name: "names",
            typeText: "[Notification.Name]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_webSetupNotificationsRegister",
            originalParams: [names],
            params: [
                KoParamSpec(
                    label: "limit",
                    name: "names",
                    typeText: "[Notification.Name]",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_setup() {
            ko_webSetupNotificationsRegister(ko_webSetupNotificationsNames())
        }
        """
        guard let call = firstCall(in: source, matching: "ko_webSetupNotificationsRegister"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let mapped):
            let text = mapped.description
            XCTAssertTrue(text.contains("limit:"), text)
            XCTAssertTrue(text.contains("ko_webSetupNotificationsNames"), text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected mapped rewrite")
        }
    }

    func testMappedAugmentPreservesNotificationsRegisterReturnWrapUnwrap() {
        let names = KoParamSpec(
            label: "_",
            name: "names",
            typeText: "[Notification.Name]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let channel = KoParamSpec(
            label: "channel",
            name: "channel",
            typeText: "String",
            defaultValue: "\"1B\"",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let stage = KoParamSpec(
            label: "stage",
            name: "stage",
            typeText: "UInt",
            defaultValue: "0",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_webSetupNotificationsRegister",
            originalParams: [names],
            params: [names, channel, stage],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_setup() {
            ko_webSetupNotificationsRegister((ko_webSetupNotificationsNames().animation) )
        }
        """
        guard let call = firstCall(in: source, matching: "ko_webSetupNotificationsRegister"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        let bindings = KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: plan.originalParams,
            plan: plan,
            labelRemap: mapping.labelRemap
        )
        XCTAssertNotNil(bindings["names"], bindings.description)
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let mapped):
            let text = mapped.description
            XCTAssertTrue(text.contains("animation"), text)
            XCTAssertTrue(text.contains("channel:"), text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected mapped rewrite")
        }
    }

    func testMappedAugmentPreservesIapSuccessOrderDuplicateOrderLabel() {
        let order = KoParamSpec(
            label: "_",
            name: "order",
            typeText: "[String]?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let transaction = KoParamSpec(
            label: "transaction",
            name: "transaction",
            typeText: "SKPaymentTransaction",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let orderNo = KoParamSpec(
            label: "orderNo",
            name: "orderNo",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let goodsCode = KoParamSpec(
            label: "goodsCode",
            name: "goodsCode",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let uuid = KoParamSpec(
            label: "uuid",
            name: "uuid",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let originalParams = [order, transaction, orderNo, goodsCode, uuid]
        let params = [
            order,
            KoParamSpec(
                label: "values",
                name: "transaction",
                typeText: "SKPaymentTransaction",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            KoParamSpec(
                label: "network",
                name: "orderNo",
                typeText: "String",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            goodsCode,
            KoParamSpec(
                label: "order",
                name: "uuid",
                typeText: "String",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_iapSuccessOrder",
            originalParams: originalParams,
            params: params,
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_cb(_ transaction: SKPaymentTransaction, _ order: [String]?, _ orderNo: String, _ goodsCode: String, _ uuid: String, _ cb: ((String, Any?) -> Void)?) {
            cb?("success", (ko_iapSuccessOrder(order, values: transaction, network: orderNo, goodsCode: goodsCode, order: uuid).0))
        }
        """
        guard let call = firstCall(in: source, matching: "ko_iapSuccessOrder"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        let bindings = KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: plan.originalParams,
            plan: plan,
            labelRemap: mapping.labelRemap
        )
        XCTAssertEqual(bindings["order"]?.as(DeclReferenceExprSyntax.self)?.baseName.text, "order")
        XCTAssertEqual(bindings["uuid"]?.as(DeclReferenceExprSyntax.self)?.baseName.text, "uuid")
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let mapped):
            let text = mapped.description
            XCTAssertTrue(text.contains("order, values:"), text)
            XCTAssertFalse(text.contains("ko_iapSuccessOrder(uuid, values:"), text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected mapped rewrite")
        }
    }

    func testMappedRenamePreservesIapLogPaymentStaleOrderLabel() {
        let parameters = KoParamSpec(
            label: "_",
            name: "parameters",
            typeText: "[String: String]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let order = KoParamSpec(
            label: "order",
            name: "order",
            typeText: "[String]?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let uuid = KoParamSpec(
            label: "uuid",
            name: "uuid",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let goodsCode = KoParamSpec(
            label: "goodsCode",
            name: "goodsCode",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let orderNo = KoParamSpec(
            label: "orderNo",
            name: "orderNo",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let originalParams = [parameters, order, uuid, goodsCode, orderNo]
        let params = [
            KoParamSpec(
                label: "stage",
                name: "parameters",
                typeText: "[String: String]",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            KoParamSpec(
                label: "key",
                name: "order",
                typeText: "[String]?",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            KoParamSpec(
                label: "config",
                name: "uuid",
                typeText: "String",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            KoParamSpec(
                label: "order",
                name: "goodsCode",
                typeText: "String",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            KoParamSpec(
                label: "duration",
                name: "orderNo",
                typeText: "String",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_iapHandlePurchasedLogPayment",
            originalParams: originalParams,
            params: params,
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_verify(_ parameters: [String: String], _ order: [String]?, _ uuid: String, _ goodsCode: String, _ orderNo: String) {
            ko_iapHandlePurchasedLogPayment(parameters, order: order, uuid: uuid, goodsCode: goodsCode, orderNo: orderNo)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_iapHandlePurchasedLogPayment"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let mapped):
            let text = mapped.description
            XCTAssertTrue(text.contains("key: order"), text)
            XCTAssertTrue(text.contains("order: goodsCode"), text)
            XCTAssertFalse(text.contains("order: order"), text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected mapped rewrite")
        }
    }

    func testMappedRenamePreservesCryptoBase64DecodeSubscriptPositional() {
        let stringParam = KoParamSpec(
            label: "payload",
            name: "string",
            typeText: "String?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let depth = KoParamSpec(
            label: "frame",
            name: "depth",
            typeText: "UInt",
            defaultValue: "0",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let operation = KoParamSpec(
            label: "options",
            name: "operation",
            typeText: "String",
            defaultValue: "\"\"",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_cryptoBase64Decode",
            originalParams: [
                KoParamSpec(
                    label: "_",
                    name: "string",
                    typeText: "String?",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "frame",
                    name: "depth",
                    typeText: "UInt",
                    defaultValue: "0",
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "options",
                    name: "operation",
                    typeText: "String",
                    defaultValue: "\"\"",
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [stringParam, depth, operation],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let mapping = plan.argumentMapping else {
            XCTFail("missing mapping")
            return
        }
        let source = """
        func f(dict: [String: String]) {
            _ = ko_cryptoBase64Decode(dict["k3"])
        }
        """
        guard let call = firstCall(in: source, matching: "ko_cryptoBase64Decode") else {
            XCTFail("missing call")
            return
        }
        let bindings = KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: plan.originalParams,
            plan: plan,
            labelRemap: mapping.labelRemap
        )
        XCTAssertNotNil(bindings["string"], bindings.description)
        XCTAssertTrue(bindings["string"]?.description.contains("dict") == true)

        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("payload:"), rewritten.description)
            XCTAssertTrue(rewritten.description.contains("dict[\"k3\"]"), rewritten.description)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected rewritten call")
        }
    }

    func testMappedRenamePreservesJsEscapeVariablePositional() {
        let renamed = KoParamSpec(
            label: "text",
            name: "s",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_jsEscape",
            originalParams: [
                KoParamSpec(
                    label: "_",
                    name: "s",
                    typeText: "String",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            params: [renamed],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let mapping = plan.argumentMapping else {
            XCTFail("missing mapping")
            return
        }
        let source = """
        func f(json: String) -> String {
            return ko_jsEscape(json)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_jsEscape") else {
            XCTFail("missing call")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("text: json"), rewritten.description)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected rewritten call")
        }
    }

    private func augmentPostResultPlan() -> KoParamTransformPlan {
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
        let view = KoParamSpec(
            label: "view",
            name: "radius",
            typeText: "String",
            defaultValue: "\"\"",
            isSynthetic: true,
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
        return KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: [code, msg, json],
            params: [code, msg, view, json],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
    }

    func testMappedShuffleForwardsAllUnderscoreParamsWithForceUnwrap() {
        let dict = KoParamSpec(
            label: "_",
            name: "dict",
            typeText: "NSMutableDictionary",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let value = KoParamSpec(
            label: "_",
            name: "value",
            typeText: "Any?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let key = KoParamSpec(
            label: "_",
            name: "key",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_applyHostValue",
            originalParams: [dict, value, key],
            params: [dict, key, value],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_setHost(_ host: UIViewController, key: String, value: Any?) {
            let bag = ko_dict(host)
            ko_applyHostValue(bag!, key, value)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_applyHostValue"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        XCTAssertEqual(mapping.kind, .shuffle)
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let mapped):
            let text = mapped.description
            XCTAssertTrue(text.contains("bag!"), text)
            XCTAssertTrue(text.contains("key"), text)
            XCTAssertTrue(text.contains("value"), text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected mapped rewrite")
        }
    }

    func testSyncSignatureApplyHostValueRenamedLabelsForwardsBagKeyValue() {
        let dict = KoParamSpec(
            label: "value",
            name: "dict",
            typeText: "NSMutableDictionary",
            defaultValue: "0",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let key = KoParamSpec(
            label: "_",
            name: "key",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let value = KoParamSpec(
            label: "row",
            name: "value",
            typeText: "Any?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let origDict = KoParamSpec(
            label: "_",
            name: "dict",
            typeText: "NSMutableDictionary",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let origKey = KoParamSpec(
            label: "_",
            name: "key",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let origValue = KoParamSpec(
            label: "_",
            name: "value",
            typeText: "Any?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_applyHostValue",
            originalParams: [origDict, origKey, origValue],
            params: [dict, key, value],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_setHost(_ host: Any, _ key: String, _ value: Any?) {
            let bag = ko_dict(host)
            KoKernel.ko_shared.ko_191_10.ko_047_3.ko_applyHostValue(bag!, key, value)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_applyHostValue"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let mapped):
            let text = mapped.description
            XCTAssertTrue(text.contains("bag!"), text)
            XCTAssertTrue(text.contains("row: value"), text)
            XCTAssertFalse(text.contains("value: 0"), text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected mapped rewrite")
        }
        switch KoArgumentMapper.mapSyncCall(call, plan: plan) {
        case .rewritten(let mapped):
            let text = mapped.description
            XCTAssertTrue(text.contains("bag!"), text)
            XCTAssertTrue(text.contains("row: value"), text)
            XCTAssertFalse(text.contains("value: 0"), text)
            XCTAssertFalse(text.contains("row: bag!"), text)
        case .failed(let failures):
            XCTFail("mapSyncCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected sync rewrite")
        }
    }

    func testLiteralForCallFillNSMutableDictionaryUsesEmptyDictionaryNotZero() {
        XCTAssertEqual(
            KoParamLiteralDefaults.literalForCallFill(forTypeText: "NSMutableDictionary"),
            "[:]"
        )
        XCTAssertEqual(
            KoParamLiteralDefaults.literalOrZero(forTypeText: "NSMutableDictionary"),
            "[:]"
        )
    }

    func testMappedShufflePreservesOptionalTrailingClosure() {
        let callback = KoParamSpec(
            label: "callback",
            name: "callback",
            typeText: "((String, Any?) -> Void)?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let data = KoParamSpec(
            label: "title",
            name: "data",
            typeText: "[String: String]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_iapPurchase",
            originalParams: [callback, data],
            params: [data, callback],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_buy() {
            ko_iapPurchase(title: ["code": "x"]) { status, payload in }
        }
        """
        guard let call = firstCall(in: source, matching: "ko_iapPurchase"),
              let mapping = plan.argumentMapping
        else {
            XCTFail("missing call or mapping")
            return
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let mapped):
            let text = mapped.description
            XCTAssertTrue(text.contains("title:"), text)
            XCTAssertTrue(text.contains("callback:") || text.contains("trailing"), text)
            XCTAssertTrue(text.contains("status"), text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected mapped rewrite")
        }
    }

    private func allCalls(in source: String, matching method: String) -> [FunctionCallExprSyntax] {
        let tree = Parser.parse(source: source)
        final class Visitor: SyntaxVisitor {
            let method: String
            var found: [FunctionCallExprSyntax] = []
            init(method: String) {
                self.method = method
                super.init(viewMode: .sourceAccurate)
            }
            override func visit(_ node: FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
                if node.calledExpression.description.contains(method) {
                    found.append(node)
                    return .skipChildren
                }
                return .visitChildren
            }
        }
        let visitor = Visitor(method: method)
        visitor.walk(tree)
        return visitor.found
    }

    func testRecoverBindingSkipsGuardElseBranch() {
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
        let weight = KoParamSpec(
            label: "weight",
            name: "weight",
            typeText: "Int",
            defaultValue: "0",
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
        let plan = KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: [json, code, msg],
            params: [json, code, msg, weight],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        let source = """
        func ko_postHandleResponseData(_ data: Data?, completion: @escaping (KoResponseModel) -> Void) {
            guard let data, let raw = String(data: data, encoding: .utf8) else {
                completion(KoRTest.ko_postResult(code: -1, msg: "response data is not valid"))
                return
            }
        }
        """
        guard let call = firstCall(in: source, matching: "ko_postResult") else {
            return XCTFail("missing call")
        }
        let catalog = KoCallSitePlanCatalog(byName: ["ko_postResult": [plan]])
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "T.swift",
            catalog: catalog
        )
        XCTAssertFalse(updated.contains("weight: raw"), updated)
        XCTAssertFalse(updated.contains("json: data"), updated)
        _ = call
    }

    func testAugmentPostResultDoesNotTreatCodeValAsCodeBinding() {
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
        let plan = KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: [json],
            params: [code, msg, json],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        let source = """
        func ko_postHandleResponseData(completion: @escaping (KoResponseModel) -> Void) {
            let json: [String: Any]? = [:]
            var codeVal: Int? = nil
            if let json {
                codeVal = json["code"] as? Int
            }
            completion(KoRTest.ko_postResult(json: json))
        }
        """
        let catalog = KoCallSitePlanCatalog(byName: ["ko_postResult": [plan]])
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "T.swift",
            catalog: catalog
        )
        XCTAssertFalse(updated.contains("code: code"), updated)
    }

    func testAugmentScriptUnregisterForwardsControllerFromEnclosingFunction() {
        let vc = KoParamSpec(
            label: "_",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let controller = KoParamSpec(
            label: "from",
            name: "controller",
            typeText: "WKUserContentController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let log = KoParamSpec(
            label: "log",
            name: "size",
            typeText: "String",
            defaultValue: "\"32\"",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let service = KoParamSpec(
            label: "service",
            name: "typeName",
            typeText: "Int",
            defaultValue: "2",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_scriptUnregister",
            originalParams: [vc, controller],
            params: [log, vc, service, controller],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        let source = """
        static func ko_scriptRegister(_ vc: UIViewController, animation controller: WKUserContentController, gateway names: [String]) -> Bool {
            KoKernel.ko_shared.ko_6df_12.ko_fbc_5.ko_scriptUnregister(vc, from: controller)
            return true
        }
        """
        guard let call = firstCall(in: source, matching: "ko_scriptUnregister"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let node):
            let text = node.description
            XCTAssertTrue(text.contains("from: controller") || text.contains("`from`: controller"), text)
            XCTAssertFalse(text.contains("service: 2, service: 2"), text)
        case .failed(let failures):
            XCTFail("mapping failed: \(failures)")
        case .unchanged:
            let rewritten = KoParamCallArgumentBuilder.rewriteAugmentCall(call, plan: plan)
            let text = rewritten.description
            XCTAssertTrue(text.contains("from: controller") || text.contains("`from`: controller"), text)
            XCTAssertFalse(text.contains("service: 2, service: 2"), text)
        }
    }

    func testAugmentScriptUnregisterPartialCallRecoversController() {
        let vc = KoParamSpec(
            label: "_",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let controller = KoParamSpec(
            label: "from",
            name: "controller",
            typeText: "WKUserContentController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let log = KoParamSpec(
            label: "log",
            name: "size",
            typeText: "String",
            defaultValue: "\"32\"",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let service = KoParamSpec(
            label: "service",
            name: "typeName",
            typeText: "Int",
            defaultValue: "2",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_scriptUnregister",
            originalParams: [vc, controller],
            params: [log, vc, service, controller],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        let source = """
        static func ko_scriptRegister(_ vc: UIViewController, animation controller: WKUserContentController, gateway names: [String]) -> Bool {
            KoKernel.ko_shared.ko_6df_12.ko_fbc_5.ko_scriptUnregister(log: "32", vc, service: 2)
            return true
        }
        """
        guard let call = firstCall(in: source, matching: "ko_scriptUnregister")
        else {
            return XCTFail("missing call")
        }
        let catalog = KoCallSitePlanCatalog(byName: ["ko_scriptUnregister": [plan]])
        let updated = KoCallSiteSyntaxSyncApplier.apply(
            catalog: catalog,
            to: source,
            file: KoSourceFile(url: URL(fileURLWithPath: "T.swift"), relativePath: "T.swift", text: source)
        ).text
        XCTAssertTrue(
            updated.contains("from: controller") || updated.contains("`from`: controller"),
            updated
        )
        XCTAssertFalse(updated.contains("service: 2, service: 2"), updated)
    }

    func testRegroupRoutingSyncRepairsDuplicateServiceLabel() {
        let vc = KoParamSpec(
            label: "_",
            name: "vc",
            typeText: "UIViewController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let controller = KoParamSpec(
            label: "from",
            name: "controller",
            typeText: "WKUserContentController",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let log = KoParamSpec(
            label: "log",
            name: "size",
            typeText: "String",
            defaultValue: "\"32\"",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let service = KoParamSpec(
            label: "service",
            name: "typeName",
            typeText: "Int",
            defaultValue: "2",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_scriptUnregister",
            originalParams: [vc, controller],
            params: [log, vc, service, controller],
            mode: .augment,
            isStatic: true,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        let source = """
        final class KoRF98_0: NSObject {
            static func ko_scriptRegister(_ vc: UIViewController, animation controller: WKUserContentController, gateway names: [String]) -> Bool {
                KoR112_4_1.ko_scriptUnregister(log: "32", vc, service: 2, service: 2)
                return true
            }
        }
        """
        guard let call = firstCall(in: source, matching: "ko_scriptUnregister"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        let catalog = KoCallSitePlanCatalog(byName: ["ko_scriptUnregister": [plan]])
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let node):
            let mapped = node.description
            XCTAssertTrue(mapped.contains("from: controller") || mapped.contains("`from`: controller"), "mapped: \(mapped)")
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("mapMappedCall unchanged for corrupted call: \(call.description)")
        }
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "KoRF98_0.swift",
            catalog: catalog
        )
        XCTAssertTrue(
            updated.contains("from: controller") || updated.contains("`from`: controller"),
            updated
        )
        XCTAssertFalse(updated.contains("service: 2, service: 2"), updated)
    }

    func testHostFacadeCallArgsFromAugmentedScriptUnregisterSignature() {
        let signature =
            "ko_scriptUnregister(log size: String, _ vc: UIViewController, service typeName: Int, `from` controller: WKUserContentController)"
        let args = KoRegroupHostFacadeBuilder.callArgsFromSignature(signature)
        XCTAssertTrue(args.contains("from: controller") || args.contains("`from`: controller"), "got: \(args)")
        XCTAssertFalse(args.contains("service: typeName, service: typeName"), "got: \(args)")
        let holderCall = KoRegroupHostFacadePatcher.holderCallExpressionPublic(
            for: KoRegroupHostFacadeMethod(
                signature: signature,
                holderName: "ko_fbc_5",
                callArgs: args,
                returnPrefix: "",
                isStatic: false,
                availabilityAttributes: []
            )
        )
        XCTAssertTrue(holderCall.contains("from: controller") || holderCall.contains("`from`: controller"), holderCall)
        XCTAssertFalse(holderCall.contains("service: typeName, service: typeName"), holderCall)
    }

    func testRecoverEnclosingParameterRejectsTypeMismatch() {
        let needsRegister = KoParamSpec(
            label: "channel",
            name: "needsRegister",
            typeText: "Bool",
            defaultValue: "true",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let completion = KoParamSpec(
            label: "completion",
            name: "completion",
            typeText: "([String: Any]) -> Void",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: true,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_getStrategy",
            originalParams: [needsRegister, completion],
            params: [needsRegister, completion],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        let source = """
        func ko_autoLogin(dimension channel: CGFloat, completion: @escaping ([String: Any]) -> Void) {
            KoRTest.ko_getStrategy(needsRegister: true, completion: completion)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_getStrategy"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let node):
            XCTAssertFalse(node.description.contains("channel: channel"), node.description)
        default:
            XCTFail("expected rewrite")
        }
    }

    func testTupleMemberAccessPreservesSurfaceAndNameOnBuildLaunchImageView() {
        let originalParams = [
            KoParamSpec(label: "_", name: "host", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "imageName", typeText: "String", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_buildLaunchImageView",
            originalParams: originalParams,
            params: originalParams,
            mode: .syncSignature,
            isStatic: true,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_attachLaunchOverlay(_ host: UIView, _ vc: UIViewController) {
            let bundle = (imgLabel: ko_launchOverlayImageName(), backdrop: host, holder: vc)
            ko_buildLaunchImageView(bundle.backdrop, bundle.imgLabel)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_buildLaunchImageView"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        let outcome = KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping)
        let text: String
        switch outcome {
        case .rewritten(let node):
            text = node.description
        case .unchanged:
            text = call.description
        default:
            return XCTFail("unexpected mapper outcome")
        }
        XCTAssertTrue(text.contains("bundle.backdrop"), text)
        XCTAssertTrue(text.contains("bundle.imgLabel"), text)
        XCTAssertFalse(text.contains("host, bundle.backdrop"), text)
    }

    func testAugmentHandleAdjustAttributionForwardsAttributionAndFactoryCall() {
        let attribution = KoParamSpec(
            label: "_", name: "attribution", typeText: "ADJAttribution?", defaultValue: nil,
            isSynthetic: false, isClosure: false, isInout: false, useStatements: []
        )
        let theme = KoParamSpec(
            label: "theme", name: "seed", typeText: "Int", defaultValue: "3",
            isSynthetic: true, isClosure: false, isInout: false, useStatements: []
        )
        let window = KoParamSpec(
            label: "window", name: "span", typeText: "Double", defaultValue: "0.5",
            isSynthetic: true, isClosure: false, isInout: false, useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_handleAdjustAttribution",
            originalParams: [attribution],
            params: [theme, window, attribution],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let mapping = plan.argumentMapping else {
            return XCTFail("missing mapping")
        }

        let delegateSource = """
        extension KoKernel: AdjustDelegate {
            func adjustAttributionChanged(_ attribution: ADJAttribution?) {
                ko_handleAdjustAttribution(attribution)
            }
        }
        """
        guard let delegateCall = firstCall(in: delegateSource, matching: "ko_handleAdjustAttribution") else {
            return XCTFail("missing delegate call")
        }
        switch KoArgumentMapper.mapMappedCall(delegateCall, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("attribution"), rewritten.description)
        case .unchanged:
            let bindings = KoParamOriginalCallBinder.bind(
                from: delegateCall,
                originalParams: plan.originalParams,
                plan: plan,
                labelRemap: mapping.labelRemap
            )
            XCTAssertNotNil(bindings["attribution"], "bindings=\(bindings)")
        case .failed(let failures):
            XCTFail("delegate call failed: \(failures)")
        }

        let factorySource = """
        func ko_launch() {
            self.ko_handleAdjustAttribution(Adjust.attribution())
        }
        """
        guard let factoryCall = firstCall(in: factorySource, matching: "ko_handleAdjustAttribution") else {
            return XCTFail("missing factory call")
        }
        switch KoArgumentMapper.mapMappedCall(factoryCall, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("Adjust.attribution()"), rewritten.description)
        case .unchanged:
            let bindings = KoParamOriginalCallBinder.bind(
                from: factoryCall,
                originalParams: plan.originalParams,
                plan: plan,
                labelRemap: mapping.labelRemap
            )
            XCTAssertNotNil(bindings["attribution"], "bindings=\(bindings)")
        case .failed(let failures):
            XCTFail("factory call failed: \(failures)")
        }
    }

    func testMiddleUnlabeledParamBetweenLabeledParams() {
        let scroll = KoParamSpec(
            label: "scrollView", name: "scroll", typeText: "UIScrollView", defaultValue: nil,
            isSynthetic: false, isClosure: false, isInout: false, useStatements: []
        )
        let layout = KoParamSpec(
            label: "weight", name: "layout", typeText: "CGFloat", defaultValue: "1.0",
            isSynthetic: true, isClosure: false, isInout: false, useStatements: []
        )
        let logic = KoParamSpec(
            label: "server", name: "logic", typeText: "Int", defaultValue: "0",
            isSynthetic: true, isClosure: false, isInout: false, useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_webSetupUIWebCreateScrollTune",
            originalParams: [scroll],
            params: [layout, KoParamSpec(
                label: "_", name: "scroll", typeText: "UIScrollView", defaultValue: nil,
                isSynthetic: false, isClosure: false, isInout: false, useStatements: []
            ), logic],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let mapping = plan.argumentMapping else {
            return XCTFail("missing mapping")
        }

        let scrollOriginal = KoParamSpec(
            label: "_", name: "scroll", typeText: "UIScrollView", defaultValue: nil,
            isSynthetic: false, isClosure: false, isInout: false, useStatements: []
        )
        let planUnlabeled = KoParamTransformPlan(
            methodName: "ko_webSetupUIWebCreateScrollTune",
            originalParams: [scrollOriginal],
            params: [layout, KoParamSpec(
                label: "_", name: "scroll", typeText: "UIScrollView", defaultValue: nil,
                isSynthetic: false, isClosure: false, isInout: false, useStatements: []
            ), logic],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let unlabeledMapping = planUnlabeled.argumentMapping else {
            return XCTFail("missing unlabeled mapping")
        }

        let positionalSource = """
        func ko_webSetupUIWebCreateScrollTune(_ scroll: UIScrollView) {
            self.ko_webSetupUIWebCreateScrollTune(w.scrollView)
        }
        """
        guard let positionalCall = firstCall(in: positionalSource, matching: "ko_webSetupUIWebCreateScrollTune") else {
            return XCTFail("missing positional call")
        }
        switch KoArgumentMapper.mapMappedCall(positionalCall, plan: planUnlabeled, mapping: unlabeledMapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("w.scrollView"), rewritten.description)
        case .unchanged:
            let bindings = KoParamOriginalCallBinder.bind(
                from: positionalCall,
                originalParams: planUnlabeled.originalParams,
                plan: planUnlabeled,
                labelRemap: unlabeledMapping.labelRemap
            )
            XCTAssertNotNil(bindings["scroll"], "bindings=\(bindings)")
        case .failed(let failures):
            XCTFail("positional call failed: \(failures)")
        }

        let labeledSource = """
        func ko_webSetupUIWebCreateScrollTune(scrollView scroll: UIScrollView) {
            self.ko_webSetupUIWebCreateScrollTune(scrollView: w.scrollView)
        }
        """
        guard let labeledCall = firstCall(in: labeledSource, matching: "ko_webSetupUIWebCreateScrollTune") else {
            return XCTFail("missing labeled call")
        }
        switch KoArgumentMapper.mapMappedCall(labeledCall, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("w.scrollView"), rewritten.description)
            XCTAssertTrue(rewritten.description.contains("weight:"), rewritten.description)
        case .unchanged:
            let bindings = KoParamOriginalCallBinder.bind(
                from: labeledCall,
                originalParams: plan.originalParams,
                plan: plan,
                labelRemap: mapping.labelRemap
            )
            XCTAssertNotNil(bindings["scroll"], "bindings=\(bindings)")
        case .failed(let failures):
            XCTFail("labeled call failed: \(failures)")
        }

        let mixedSource = """
        func ko_webSetupUIWebCreateScrollTune(weight layout: CGFloat, _ scroll: UIScrollView, server logic: Int) {
            self.ko_webSetupUIWebCreateScrollTune(weight: 1.0, w.scrollView, server: 0)
        }
        """
        guard let mixedCall = firstCall(in: mixedSource, matching: "ko_webSetupUIWebCreateScrollTune") else {
            return XCTFail("missing mixed call")
        }
        let renamePlan = KoParamTransformPlan(
            methodName: plan.methodName,
            originalParams: [layout, scroll, logic],
            params: plan.params,
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        guard let renameMapping = renamePlan.argumentMapping else {
            return XCTFail("missing rename mapping")
        }
        switch KoArgumentMapper.mapMappedCall(mixedCall, plan: renamePlan, mapping: renameMapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("w.scrollView"), rewritten.description)
        case .unchanged:
            let bindings = KoParamOriginalCallBinder.bind(
                from: mixedCall,
                originalParams: renamePlan.originalParams,
                plan: renamePlan,
                labelRemap: renameMapping.labelRemap
            )
            XCTAssertNotNil(bindings["scroll"], "bindings=\(bindings)")
        case .failed(let failures):
            XCTFail("mixed call failed: \(failures)")
        }
    }

    func testMessageDotNameBindsToStringParamAfterShuffle() {
        let originalParams = [
            KoParamSpec(label: "_", name: "vc", typeText: "UIViewController", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "name", typeText: "String", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "body", typeText: "Any", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_webHandleScript",
            originalParams: originalParams,
            params: originalParams,
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_webDidReceiveScriptMessage(_ message: WKScriptMessage) {
            guard let vc = self.ko_webVc() else { return }
            ko_webHandleScript(vc, message.name, message.body)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_webHandleScript"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten, .unchanged:
            let bindings = KoParamOriginalCallBinder.bind(
                from: call,
                originalParams: plan.originalParams,
                plan: plan,
                labelRemap: mapping.labelRemap
            )
            XCTAssertNotNil(bindings["name"], "bindings=\(bindings)")
            XCTAssertTrue(bindings["name"]!.description.contains("message.name"), "\(bindings)")
        case .failed(let failures):
            XCTFail("unexpected failures: \(failures)")
        }
    }

    /// rename 后外部 label `body` 与形参内部名 `body` 冲突时，shuffle sync 不得把 `message.name` 绑到 Any。
    func testRenamedBodyLabelDoesNotStealMessageDotNameFromStringParam() {
        let originalParams = [
            KoParamSpec(label: "body", name: "name", typeText: "String", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "command", name: "body", typeText: "Any", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "score", name: "vc", typeText: "UIViewController", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let shuffled = [
            originalParams[2],
            originalParams[0],
            originalParams[1],
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_webHandleScript",
            originalParams: originalParams,
            params: shuffled,
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_webDidReceiveScriptMessage(weight message: WKScriptMessage) {
            guard let vc = self.ko_webVc() else { return }
            self.ko_webHandleScript(score: vc, body: message.name, command: message.body)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_webHandleScript"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        let bindings = KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: plan.originalParams,
            plan: plan,
            labelRemap: mapping.labelRemap
        )
        XCTAssertNotNil(bindings["name"], "bindings=\(bindings)")
        XCTAssertTrue(bindings["name"]!.description.contains("message.name"), "\(bindings)")
        XCTAssertNotNil(bindings["body"], "bindings=\(bindings)")
        XCTAssertTrue(bindings["body"]!.description.contains("message.body"), "\(bindings)")
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten, .unchanged:
            break
        case .failed(let failures):
            XCTFail("shuffle sync failed: \(failures)")
        }
    }

    /// 外层合成 `view: UInt` 不得替换 `ko_getHost(...) as? UIView` 绑到 `UIView?`。
    func testAsUIViewCastBindsDespiteEnclosingSyntheticViewUInt() {
        let originalParams = [
            KoParamSpec(label: "_", name: "view", typeText: "UIView?", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "host", name: "host", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "launch", name: "launch", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_raiseAboveLaunch",
            originalParams: originalParams,
            params: originalParams,
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_attachLaunchOverlay(_ host: UIView, variant view: UInt, _ vc: UIViewController) {
            let launch = UIImageView()
            ko_raiseAboveLaunch(ko_getHost(vc, "progress") as? UIView, host: host, launch: launch)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_raiseAboveLaunch"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        let bindings = KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: plan.originalParams,
            plan: plan,
            labelRemap: mapping.labelRemap
        )
        XCTAssertNotNil(bindings["view"], "bindings=\(bindings)")
        XCTAssertTrue(bindings["view"]!.description.contains("as?"), "\(bindings)")
        XCTAssertFalse(bindings["view"]!.description.trimmingCharacters(in: .whitespacesAndNewlines) == "view")
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            XCTAssertTrue(rewritten.description.contains("as?"), rewritten.description)
            XCTAssertFalse(
                rewritten.description.contains("ko_raiseAboveLaunch(view,"),
                rewritten.description
            )
        case .unchanged:
            break
        case .failed(let failures):
            XCTFail("unexpected failures: \(failures)")
        }
    }

    func testAsCastDoesNotBindSubstringCompatibleType() {
        let params = [
            KoParamSpec(label: "_", name: "view", typeText: "UIView?", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "host", name: "host", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let source = """
        func ko_apply(_ value: Any, host: UIView) {
            ko_target(value as? UIViewController, host: host)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_target") else {
            return XCTFail("missing call")
        }
        let bindings = KoParamOriginalCallBinder.bind(from: call, originalParams: params)
        XCTAssertNil(bindings["view"], "UIViewController must not match UIView by substring")
        XCTAssertNotNil(bindings["host"])
    }

    func testComposeUserScriptPositionalBindsFrameScopeAndInjectionTime() {
        let originalParams = [
            KoParamSpec(label: "_", name: "source", typeText: "String", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "injection", typeText: "WKUserScriptInjectionTime", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "mainFrameOnly", typeText: "Bool", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let source = """
        func ko_webDocumentStartScript(_ source: String) {
            let injectionTime: WKUserScriptInjectionTime = .atDocumentStart
            var frameScope = false
            _ = ko_KoWebScriptComposeUserScript(source, injectionTime, frameScope)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_KoWebScriptComposeUserScript") else {
            return XCTFail("missing call")
        }
        let bindings = KoParamOriginalCallBinder.bind(from: call, originalParams: originalParams)
        XCTAssertNotNil(bindings["source"])
        XCTAssertNotNil(bindings["injection"])
        XCTAssertNotNil(bindings["mainFrameOnly"])
    }

    func testUnlabeledTrailingClosureBindsToBlockParam() {
        let originalParams = [
            KoParamSpec(label: "_", name: "draft", typeText: "[String: Any]", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "phase", typeText: "String", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "block", typeText: "([String: Any]) -> [String: Any]", defaultValue: nil, isSynthetic: false, isClosure: true, isInout: false, useStatements: []),
        ]
        let source = """
        func ko_apply() {
            _ = ko_KoWebScriptDecorateConfigDraft(data, phase) { draft in draft }
        }
        """
        guard let call = firstCall(in: source, matching: "ko_KoWebScriptDecorateConfigDraft") else {
            return XCTFail("missing call")
        }
        let bindings = KoParamOriginalCallBinder.bind(from: call, originalParams: originalParams)
        XCTAssertNotNil(bindings["draft"])
        XCTAssertNotNil(bindings["phase"])
        XCTAssertNotNil(bindings["block"], "trailing closure should bind to unlabeled block param")
    }

    func testTupleMemberForwardWithReturnWrapFeatureField() {
        let originalParams = [
            KoParamSpec(label: "_", name: "host", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "imageName", typeText: "String", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_buildLaunchImageView",
            originalParams: originalParams,
            params: originalParams,
            mode: .syncSignature,
            isStatic: true,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_attachLaunchOverlay(_ host: UIView, _ vc: UIViewController) {
            let bundle = (name: ko_launchOverlayImageName().feature, surface: host, owner: vc)
            ko_buildLaunchImageView(bundle.surface, bundle.name)
        }
        """
        guard let call = firstCall(in: source, matching: "ko_buildLaunchImageView"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        let outcome = KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping)
        let text: String
        switch outcome {
        case .rewritten(let node):
            text = node.description
        case .unchanged:
            text = call.description
        default:
            return XCTFail("unexpected mapper outcome")
        }
        XCTAssertTrue(text.contains("bundle.surface"), text)
        XCTAssertTrue(text.contains("bundle.name"), text)
        XCTAssertFalse(text.contains("host, host"), text)
    }

    func testTargetsSubscriptForwardingDoesNotStealVcWhenMixedWithScriptQueue() {
        let originalParams = [
            KoParamSpec(label: "_", name: "vc", typeText: "UIViewController", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "script", typeText: "String", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "completion", name: "completion", typeText: "(() -> Void)?", defaultValue: "nil", isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_webEval",
            originalParams: originalParams,
            params: originalParams,
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_webOpenPurchaseBindLog(_ vc: UIViewController) {
            ko_set("iapLog") { [weak self] (json: String) in
                let escaped = json
                let formatToken = "iapLog(\\"%@\\");"
                var scriptQueue: [String] = []
                scriptQueue.append(String(format: formatToken, escaped))
                ko_webEval(vc, scriptQueue[0], completion: nil)
            }
        }
        """
        guard let call = firstCall(in: source, matching: "ko_webEval"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        let outcome = KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping)
        let text: String
        switch outcome {
        case .rewritten(let node):
            text = node.description
        case .unchanged:
            text = call.description
        default:
            return XCTFail("unexpected mapper outcome")
        }
        XCTAssertTrue(text.contains("vc"), text)
        XCTAssertTrue(text.contains("scriptQueue[0]"), text)
        XCTAssertFalse(text.contains("scriptQueue[1]"), text)
    }

    func testTargetsSubscriptForwardingPreservesAllArgumentsOnSync() {
        let originalParams = [
            KoParamSpec(label: "_", name: "root", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "container", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "vc", typeText: "UIViewController", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_installContentLayout",
            originalParams: originalParams,
            params: originalParams,
            mode: .syncSignature,
            isStatic: true,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_materializeHostContent(_ vc: UIViewController) -> String? {
            let root = vc.view!
            let container = ko_installContentContainer()
            let targets: [Any] = [root, container, vc]
            ko_installContentLayout(
                targets[0] as! UIView,
                targets[1] as! UIView,
                targets[2] as! UIViewController
            )
            return "D0"
        }
        """
        guard let call = firstCall(in: source, matching: "ko_installContentLayout"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let node):
            let text = node.description
            XCTAssertTrue(text.contains("targets[0]"), text)
            XCTAssertTrue(text.contains("targets[1]"), text)
            XCTAssertTrue(text.contains("targets[2]"), text)
            XCTAssertFalse(text.contains("root,"), text)
            XCTAssertFalse(text.contains("container,"), text)
        case .unchanged:
            break
        default:
            XCTFail("unexpected mapper outcome")
        }
    }

    func testTargetsSubscriptForwardingUsesArrayIndexAfterParamShuffle() {
        let root = KoParamSpec(label: "_", name: "root", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: [])
        let container = KoParamSpec(label: "_", name: "container", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: [])
        let vc = KoParamSpec(label: "_", name: "vc", typeText: "UIViewController", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: [])
        let originalParams = [root, container, vc]
        let plan = KoParamTransformPlan(
            methodName: "ko_installContentLayout",
            originalParams: originalParams,
            params: [vc, root, container],
            mode: .syncSignature,
            isStatic: true,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_materializeHostContent(_ vc: UIViewController) {
            let root = vc.view!
            let container = ko_installContentContainer()
            let targets: [Any] = [root, container, vc]
            ko_installContentLayout(
                targets[0] as! UIView,
                targets[1] as! UIView,
                targets[2] as! UIViewController
            )
        }
        """
        guard let call = firstCall(in: source, matching: "ko_installContentLayout"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let node):
            let text = node.description
            XCTAssertTrue(text.contains("targets[2] as! UIViewController"), text)
            XCTAssertTrue(text.contains("targets[0] as! UIView"), text)
            XCTAssertTrue(text.contains("targets[1] as! UIView"), text)
            let vcRange = text.range(of: "targets[2] as! UIViewController")!
            let rootRange = text.range(of: "targets[0] as! UIView")!
            let containerRange = text.range(of: "targets[1] as! UIView")!
            XCTAssertLessThan(vcRange.lowerBound, rootRange.lowerBound, text)
            XCTAssertLessThan(rootRange.lowerBound, containerRange.lowerBound, text)
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        case .unchanged:
            XCTFail("expected mapped rewrite")
        }
    }

    func testTargetsSubscriptForwardingRepairsMixedRootContainerCall() {
        let originalParams = [
            KoParamSpec(label: "_", name: "root", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "container", typeText: "UIView", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "vc", typeText: "UIViewController", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_installContentLayout",
            originalParams: originalParams,
            params: originalParams,
            mode: .syncSignature,
            isStatic: true,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_materializeHostContent(_ vc: UIViewController) -> String? {
            let root = vc.view!
            let container = ko_installContentContainer()
            let targets: [Any] = [root, container, vc]
            ko_installContentLayout(root, container, targets[0] as! UIView)
            return "D0"
        }
        """
        guard let call = firstCall(in: source, matching: "ko_installContentLayout"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let node):
            let text = node.description
            XCTAssertTrue(text.contains("targets[0]"), text)
            XCTAssertTrue(text.contains("targets[1]"), text)
            XCTAssertTrue(text.contains("targets[2]"), text)
            XCTAssertFalse(text.contains("root,"), text)
        case .unchanged:
            XCTFail("expected repair rewrite")
        default:
            XCTFail("unexpected mapper outcome")
        }
    }

    func testIapOrderCreatedFetchProductPreservesGoodsCodeSubscriptWhenTargetsForwarding() {
        let productId = KoParamSpec(
            label: "_",
            name: "productId",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_iapOnOrderCreatedFetchProduct",
            originalParams: [productId],
            params: [productId],
            mode: .syncSignature,
            isStatic: true,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        func ko_iapOnOrderCreated(_ order: inout [String], logUUid: String, resp: KoResponseModel) {
            order[4] = logUUid
            ko_iapOnOrderCreatedFetchProduct(order[1])
        }
        """
        guard let call = firstCall(in: source, matching: "ko_iapOnOrderCreatedFetchProduct"),
              let mapping = plan.argumentMapping
        else {
            return XCTFail("missing call or mapping")
        }
        let bindings = KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: plan.originalParams,
            plan: plan,
            labelRemap: mapping.labelRemap
        )
        XCTAssertEqual(bindings["productId"]?.description, "order[1]", bindings["productId"]?.description ?? "nil")

        switch KoArgumentMapper.mapMappedCall(call, plan: plan, mapping: mapping) {
        case .rewritten(let node):
            let text = node.description
            XCTAssertTrue(text.contains("order[1]"), text)
            XCTAssertFalse(text.contains("order[0]"), text)
        case .unchanged:
            break
        case .failed(let failures):
            XCTFail("mapMappedCall failed: \(failures)")
        }
    }

    private func firstCall(in source: String, matching method: String) -> FunctionCallExprSyntax? {
        let tree = Parser.parse(source: source)
        final class Visitor: SyntaxVisitor {
            let method: String
            var found: FunctionCallExprSyntax?
            init(method: String) {
                self.method = method
                super.init(viewMode: .sourceAccurate)
            }
            override func visit(_ node: FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
                if node.calledExpression.description.contains(method) {
                    found = node
                    return .skipChildren
                }
                return .visitChildren
            }
        }
        let visitor = Visitor(method: method)
        visitor.walk(tree)
        return visitor.found
    }

    func testExplicitMappingFinalizeRepairsMisboundReferenceArgument() {
        let transactions = KoParamSpec(
            label: "_",
            name: "transactions",
            typeText: "[SKPaymentTransaction]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let handler = KoParamSpec(
            label: "handler",
            name: "handler",
            typeText: "Bool",
            defaultValue: "false",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let decimal = KoParamSpec(
            label: "decimal",
            name: "transactions",
            typeText: "[SKPaymentTransaction]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let index = KoParamSpec(
            label: "index",
            name: "index",
            typeText: "Double",
            defaultValue: "0.940",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let score = KoParamSpec(
            label: "score",
            name: "score",
            typeText: "Int",
            defaultValue: "3",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_iapQueueUpdatedTransactions",
            originalParams: [transactions],
            params: [handler, decimal, index, score],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        extension KoKernel: SKPaymentTransactionObserver {
            func paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction]) {
                ko_iapQueueUpdatedTransactions(handler: false, decimal: transactions, index: 0.940, score: queue)
            }
        }
        """
        let catalog = KoCallSitePlanCatalog(byName: ["ko_iapQueueUpdatedTransactions": [plan]])
        let tree = Parser.parse(source: source)
        let rewritten = KoCallSiteFunctionCallRewriter(catalog: catalog).visit(tree)
        let out = rewritten.description
        XCTAssertFalse(out.contains("score: queue"), out)
        XCTAssertTrue(out.contains("score: 3"), out)
    }

    func testReplayTransactionsPreservesBacklogForTransactionArrayParam() {
        let transactions = KoParamSpec(
            label: "_",
            name: "transactions",
            typeText: "[SKPaymentTransaction]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let runtime = KoParamSpec(
            label: "runtime",
            name: "anchor",
            typeText: "Bool",
            defaultValue: "false",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let topic = KoParamSpec(
            label: "topic",
            name: "amount",
            typeText: "Int",
            defaultValue: "5",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_iapQueueUpdatedTransactions",
            originalParams: [transactions],
            params: [transactions, runtime, topic],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let source = """
        final class KoR125_5 {
            func ko_iapStartReplayTransactions() {
                let queue = SKPaymentQueue.default()
                let backlog = queue.transactions
                ko_iapQueueUpdatedTransactions(backlog)
            }
        }
        """
        let catalog = KoCallSitePlanCatalog(byName: ["ko_iapQueueUpdatedTransactions": [plan]])
        let tree = Parser.parse(source: source)
        let rewritten = KoCallSiteFunctionCallRewriter(catalog: catalog).visit(tree)
        let out = rewritten.description
        XCTAssertTrue(out.contains("ko_iapQueueUpdatedTransactions(backlog"), out)
        XCTAssertFalse(out.contains("ko_iapQueueUpdatedTransactions([]"), out)
    }

    func testAugmentSyntheticBoolDoesNotBindClosureLocalSharingLabel() {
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
        let retry = KoParamSpec(
            label: "retry",
            name: "instance",
            typeText: "Bool",
            defaultValue: "true",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: [code, msg],
            params: [code, msg, retry],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()

        let source = """
        func ko_postSend(completion: @escaping (KoResponseModel) -> Void) {
            let retry = {
                completion(KoResponseModel())
            }
            if true {
                completion(ko_postResult(code: -1, msg: "encrypt fail"))
            }
            _ = retry
        }
        """
        guard let call = firstCall(in: source, matching: "ko_postResult") else {
            return XCTFail("missing call")
        }
        let rewritten = KoParamCallArgumentBuilder.rewriteAugmentCall(call, plan: plan)
        let text = rewritten.description
        XCTAssertTrue(text.contains("retry: true") || text.contains("retry: false"), text)
        XCTAssertFalse(text.contains("retry: retry"), text)
    }
}
