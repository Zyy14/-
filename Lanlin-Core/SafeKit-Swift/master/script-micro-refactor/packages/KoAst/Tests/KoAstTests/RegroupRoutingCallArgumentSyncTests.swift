import SwiftParser
import SwiftSyntax
import XCTest
@testable import KoAst

final class RegroupRoutingCallArgumentSyncTests: XCTestCase {
    func testRemapsMisplacedUnlabeledArgumentsByVariableName() {
        let order = KoParamSpec(
            label: "_",
            name: "order",
            typeText: "inout [String]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: true,
            useStatements: []
        )
        let logUUid = KoParamSpec(
            label: "logUUid",
            name: "logUUid",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let resp = KoParamSpec(
            label: "resp",
            name: "resp",
            typeText: "KoResponseModel",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let params = [order, logUUid, resp]
        let plan = KoParamTransformPlan(
            methodName: "ko_iapOnOrderCreated",
            originalParams: params,
            params: params,
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_iapOnOrderCreated": [plan]])
        let source = """
        func ko_forward() {
            KoKernel.ko_shared.ko_206_9.ko_iapOnOrderCreated(logUUid, resp, &order)
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        let normalized = updated.replacingOccurrences(of: " ", with: "")
        XCTAssertTrue(
            normalized.contains("ko_iapOnOrderCreated(&order,logUUid:logUUid,resp:resp)"),
            normalized
        )
    }

    func testRemapsMixedInoutAndLabeledArguments() {
        let source = """
        func caller() {
            KoKernel.ko_shared.ko_206_9.ko_872_1.ko_iapOnOrderCreated(&order, logUUid: logUUid, resp: resp)
        }
        """
        let params: [KoParamSpec] = [
            KoParamSpec(
                label: "logUUid",
                name: "logUUid",
                typeText: "String",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            KoParamSpec(
                label: "resp",
                name: "resp",
                typeText: "KoResponseModel",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: false,
                useStatements: []
            ),
            KoParamSpec(
                label: "_",
                name: "order",
                typeText: "[String]",
                defaultValue: nil,
                isSynthetic: false,
                isClosure: false,
                isInout: true,
                useStatements: []
            ),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_iapOnOrderCreated",
            originalParams: params,
            params: params,
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_iapOnOrderCreated": [plan]])
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("ko_iapOnOrderCreated(logUUid: logUUid, resp: resp, &order)"))
        XCTAssertFalse(updated.contains("&order, logUUid:"))
    }

    func testRemapsLiteralLabeledArgumentsForKoWebEval() {
        let source = """
        func caller(_ vc: UIViewController) {
            KoR52F_0.ko_shared.ko_dc2_4.ko_webEval(vc, "x();", completion: nil, note: false)
        }
        """
        let params: [KoParamSpec] = [
            KoParamSpec(label: "_", name: "vc", typeText: "UIViewController", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "_", name: "script", typeText: "String", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "note", name: "device", typeText: "Bool", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "completion", name: "completion", typeText: "(() -> Void)?", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_webEval",
            originalParams: params,
            params: params,
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_webEval": [plan]])
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("note: false, completion: nil"), updated)
        XCTAssertFalse(updated.contains("completion: nil, note: false"), updated)
    }

    func testRemapsLabeledArgumentsWhenParameterOrderChanges() {
        let source = """
        func caller(response: SKProductsResponse, cb: ((String, Any?) -> Void)?, uuid: String) {
            KoRAE1_8.ko_shared8.ko_iapLogProductQueryFail(response, cb: cb, uuid: uuid)
        }
        """
        let params: [KoParamSpec] = [
            KoParamSpec(label: "_", name: "response", typeText: "SKProductsResponse", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "uuid", name: "uuid", typeText: "String", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
            KoParamSpec(label: "cb", name: "cb", typeText: "((String, Any?) -> Void)?", defaultValue: nil, isSynthetic: false, isClosure: false, isInout: false, useStatements: []),
        ]
        let plan = KoParamTransformPlan(
            methodName: "ko_iapLogProductQueryFail",
            originalParams: params,
            params: params,
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_iapLogProductQueryFail": [plan]])
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("ko_iapLogProductQueryFail(response, uuid: uuid, cb: cb)"))
        XCTAssertFalse(updated.contains("cb: cb, uuid: uuid"))
    }

    func testCallArgsFromTupleReturnSignatureIsEmpty() {
        let args = KoRegroupHostFacadeBuilder.callArgsFromSignature(
            "ko_baseHeadersCommon() -> ([String: String], String)"
        )
        XCTAssertEqual(args, "")
    }

    func testCallArgsFromSignatureIncludesTrailingClosureParameter() {
        let signature = "ko_postHandleResponseData(_ data: Data?, key: String, retries: Int, retry: @escaping () -> Void, completion: @escaping (KoResponseModel) -> Void)"
        let args = KoSignatureParamParser.callArgsFromSignature(signature)
        XCTAssertEqual(
            args,
            "data, key: key, retries: retries, retry: retry, completion: completion",
            "got: \(args)"
        )
    }

    func testHostFacadePatchPreservesClosingBracesForMultipleMethods() {
        let host = """
        final class KoR017_1 {
            static let ko_shared = KoR017_1()
        }
        """
        let patch = KoRegroupHostFacadePatch(
            hostClassName: "KoR017_1",
            fileName: "KoR017_1.swift",
            methods: [
                KoRegroupHostFacadeMethod(
                    signature: "ko_baseHeadersCommon() -> ([String: String], String)",
                    holderName: "ko_9be_1",
                    callArgs: "",
                    returnPrefix: "return ",
                    isStatic: false,
                    availabilityAttributes: []
                ),
                KoRegroupHostFacadeMethod(
                    signature: "ko_cryptoDecryptJSON(_ string: String, key: String) -> [String: Any]?",
                    holderName: "ko_9be_1",
                    callArgs: "string, key: key",
                    returnPrefix: "return ",
                    isStatic: false,
                    availabilityAttributes: []
                ),
            ]
        )
        let patched = KoRegroupHostFacadeSyntaxPatcher.patch(source: host, patch: patch)
        guard patched.contains("func ko_baseHeadersCommon()"),
              patched.contains("func ko_cryptoDecryptJSON(_ string: String, key: String)")
        else {
            XCTFail("missing facade methods:\n\(patched)")
            return
        }
        let tree = Parser.parse(source: patched)
        let hostDecl = tree.statements.compactMap { $0.item.as(ClassDeclSyntax.self) }.first
        guard let hostDecl else {
            XCTFail("missing host class:\n\(patched)")
            return
        }
        let funcs = hostDecl.memberBlock.members.compactMap { $0.decl.as(FunctionDeclSyntax.self) }
        guard funcs.count == 2 else {
            XCTFail("expected 2 facade methods, got \(funcs.count):\n\(patched)")
            return
        }
        for funcDecl in funcs {
            XCTAssertNotNil(funcDecl.body, funcDecl.name.text)
        }
        XCTAssertTrue(
            patched.contains("ko_9be_1.ko_baseHeadersCommon()"),
            "zero-arg facade forward must call with ():\n\(patched)"
        )
    }

    func testLayer2BlocksAppendAfterHostClosingBrace() {
        let host = """
        final class KoR017_1 {
            func ko_foo() {
                return 1
            }
        }
        """
        let nested = """
        final class KoR9BE_1 {
            func ko_bar() {}
        }
        """
        let merged = KoRegroupFilePlacement.appendLayer2Blocks(
            to: host,
            hostTypeName: "KoR017_1",
            blocks: [nested]
        )
        let tree = Parser.parse(source: merged)
        let topLevelTypes = tree.statements.compactMap { stmt -> String? in
            if let cls = stmt.item.as(ClassDeclSyntax.self) { return cls.name.text }
            return nil
        }
        XCTAssertEqual(topLevelTypes, ["KoR017_1", "KoR9BE_1"])
    }

    func testLayer2AppendIgnoresBracesInsideStringLiterals() {
        let host = """
        final class KoR017_1 {
            func ko_foo() {
                let corpusPrep: () -> String = {
                    return "https:\\n        }\\n    }\\n\\n    func ko_other() {"
                }
                let _ = corpusPrep()
            }
        }
        """
        let nested = """
        final class KoR9BE_1 {
            func ko_bar() {}
        }
        """
        let merged = KoRegroupFilePlacement.appendLayer2Blocks(
            to: host,
            hostTypeName: "KoR017_1",
            blocks: [nested]
        )
        let tree = Parser.parse(source: merged)
        let topLevelTypes = tree.statements.compactMap { stmt -> String? in
            if let cls = stmt.item.as(ClassDeclSyntax.self) { return cls.name.text }
            return nil
        }
        XCTAssertEqual(topLevelTypes, ["KoR017_1", "KoR9BE_1"])
    }

    func testLayer2AppendSkipsExistingTypeBlocks() {
        let host = """
        final class KoR017_1 {
            func ko_foo() {}
        }

        final class KoR9BE_1 {
            func ko_bar() {}
        }
        """
        let duplicate = """
        final class KoR9BE_1 {
            func ko_baz() {}
        }
        """
        let merged = KoRegroupFilePlacement.appendLayer2Blocks(
            to: host,
            hostTypeName: "KoR017_1",
            blocks: [duplicate]
        )
        XCTAssertEqual(merged.components(separatedBy: "final class KoR9BE_1").count - 1, 1)
        XCTAssertFalse(merged.contains("ko_baz()"))
    }

    func testRoutingCallSyncFixesSingletonTypeQualifiedCall() {
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_showNetworkAlertBuild": KoRegroupMethodRoute(
                methodName: "ko_showNetworkAlertBuild",
                className: "KoRDC1_2",
                accessPath: "KoRDC1_2.ko_shared",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
        ]
        let source = """
        func ko_forward() {
            KoRDC1_2.ko_showNetworkAlertBuild()
        }
        """
        let synced = KoRegroupRoutingCallSync.sync(
            source: source,
            fileName: "Test.swift",
            routing: routing
        )
        XCTAssertTrue(synced.contains("KoRDC1_2.ko_shared.ko_showNetworkAlertBuild"), synced)
        XCTAssertFalse(synced.contains("KoRDC1_2.ko_showNetworkAlertBuild("))
    }

    func testCallSiteCatalogBuildCacheReusesSnapshot() throws {
        let directory = FileManager.default.temporaryDirectory
            .appendingPathComponent("koast-catalog-cache-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        defer {
            KoCallSitePlanCatalog.invalidateBuildCache(for: directory)
            try? FileManager.default.removeItem(at: directory)
        }

        let fileURL = directory.appendingPathComponent("KoRTEST_1.swift")
        try """
        final class KoRTEST_1 {
            func ko_ping() {}
        }
        """.write(to: fileURL, atomically: true, encoding: .utf8)

        let first = KoCallSitePlanCatalog.build(fromDirectory: directory)
        let second = KoCallSitePlanCatalog.build(fromDirectory: directory)
        XCTAssertEqual(first.byName.keys.sorted(), second.byName.keys.sorted())

        try """
        final class KoRTEST_1 {
            func ko_ping() {}
            func ko_pong() {}
        }
        """.write(to: fileURL, atomically: true, encoding: .utf8)

        let third = KoCallSitePlanCatalog.build(fromDirectory: directory)
        XCTAssertTrue(third.byName.keys.contains("ko_pong"))
    }

    func testSyncFillsMissingServiceLabelForIapQueueUpdatedTransactions() {
        let service = KoParamSpec(
            label: "service",
            name: "queue",
            typeText: "SKPaymentQueue",
            defaultValue: "SKPaymentQueue.default()",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let log = KoParamSpec(
            label: "log",
            name: "transactions",
            typeText: "[SKPaymentTransaction]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_iapQueueUpdatedTransactions",
            originalParams: [log],
            params: [service, log],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_iapQueueUpdatedTransactions": [plan]])
        let source = """
        func ko_forward() {
            KoKernel.ko_shared.ko_187_22.ko_iapQueueUpdatedTransactions(transactions)
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("service:"), updated)
        XCTAssertTrue(updated.contains("log: transactions"), updated)
        XCTAssertFalse(updated.contains("ko_iapQueueUpdatedTransactions(transactions)"), updated)
    }

    func testSyncDoesNotRewriteUnrelatedKoCalls() {
        let plan = KoParamTransformPlan(
            methodName: "ko_iapQueueUpdatedTransactions",
            originalParams: [],
            params: [
                KoParamSpec(
                    label: "service",
                    name: "queue",
                    typeText: "SKPaymentQueue",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
            ],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_iapQueueUpdatedTransactions": [plan]])
        let source = """
        func ko_ping() {
            ko_otherHelper("x")
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("ko_otherHelper(\"x\")"), updated)
        XCTAssertFalse(updated.contains("ko_iapQueueUpdatedTransactions"), updated)
    }

    func testSyncDetectsMissingClosureParameter() {
        let fallback = KoParamSpec(
            label: "fallback",
            name: "fallback",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let scope = KoParamSpec(
            label: "scope",
            name: "order",
            typeText: "[String]?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let block = KoParamSpec(
            label: "block",
            name: "block",
            typeText: "(inout [String: Any]) -> Void",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: true,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_iapLog",
            originalParams: [fallback, scope, block],
            params: [fallback, scope, block],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_iapLog": [plan]])
        let source = """
        func ko_forward() {
            ko_iapLog(fallback: fallback, scope: order) { m in
                m["k"] = 1
            }
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("block:") || updated.contains("{ m in"), updated)
        XCTAssertFalse(
            updated.contains("ko_iapLog(fallback: fallback, scope: order)\n"),
            updated
        )
    }

    func testWrapSyncInjectsSyntheticSourceBeforeTrailingClosure() {
        let once = KoParamSpec(
            label: "once",
            name: "once",
            typeText: "Bool",
            defaultValue: "false",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let source = KoParamSpec(
            label: "source",
            name: "zone",
            typeText: "UInt",
            defaultValue: "7",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let onUpdate = KoParamSpec(
            label: "onUpdate",
            name: "onUpdate",
            typeText: "(Bool) -> Void",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: true,
            isInout: false,
            useStatements: []
        )
        let route = KoRegroupMethodRoute(
            methodName: "ko_networkMonitorNew",
            className: "KoRTEST_1",
            accessPath: "KoRTEST_1.ko_shared",
            form: .singleton,
            wrapStyle: .newWrapper,
            syntheticParams: [source],
            originalParams: [once, onUpdate]
        )
        let redirects = ["ko_networkMonitor": "ko_networkMonitorNew"]
        let sourceCode = """
        func ko_start() {
            ko_networkMonitor(once: true) { reachable in
                _ = reachable
            }
        }
        """
        let synced = KoRegroupWrapCallSync.sync(
            source: sourceCode,
            fileName: "Test.swift",
            redirects: redirects,
            routing: ["ko_networkMonitorNew": route]
        )
        XCTAssertTrue(synced.contains("source: 7"), synced)
        XCTAssertTrue(synced.contains("once: true"), synced)
        XCTAssertTrue(synced.contains("onUpdate:") || synced.contains("{ reachable in"), synced)
    }

    func testWrapSyncInjectsSyntheticSampleBeforeLabeledClosureArgument() {
        let key = KoParamSpec(
            label: "key",
            name: "key",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let sample = KoParamSpec(
            label: "sample",
            name: "error",
            typeText: "Int",
            defaultValue: "3",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let action = KoParamSpec(
            label: "action",
            name: "action",
            typeText: "(inout [String: Any]) -> Void",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: true,
            isInout: false,
            useStatements: []
        )
        let route = KoRegroupMethodRoute(
            methodName: "ko_orderLogNew",
            className: "KoRTEST_1",
            accessPath: "KoRTEST_1.ko_shared",
            form: .singleton,
            wrapStyle: .newWrapper,
            syntheticParams: [sample],
            originalParams: [key, action]
        )
        let redirects = ["ko_orderLog": "ko_orderLogNew"]
        let sourceCode = """
        func ko_forward() {
            ko_orderLog(key: logKey, action: { m in
                m["k"] = 1
            })
        }
        """
        let synced = KoRegroupWrapCallSync.sync(
            source: sourceCode,
            fileName: "Test.swift",
            redirects: redirects,
            routing: ["ko_orderLogNew": route]
        )
        XCTAssertTrue(synced.contains("sample: 3"), synced)
        XCTAssertTrue(synced.contains("key: logKey"), synced)
        XCTAssertTrue(synced.contains("action:") || synced.contains("{ m in"), synced)
    }

    func testWrapSyncPreservesRequiredForArgOnVcNew() {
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
        let mask = KoParamSpec(
            label: "stringValue",
            name: "mask",
            typeText: "Double",
            defaultValue: "0.598",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let route = KoRegroupMethodRoute(
            methodName: "ko_vcNew",
            className: "KoR821_4",
            accessPath: "KoKernel.ko_shared.ko_49d_4.ko_821_4",
            form: .instance,
            wrapStyle: .newWrapper,
            syntheticParams: [mask],
            originalParams: [webView]
        )
        let redirects = ["ko_vc": "ko_vcNew"]
        let sourceCode = """
        func ko_webContentProcessDidTerminate(_ webView: WKWebView) -> UInt {
            let candidate = KoKernel.ko_shared.ko_49d_4.ko_821_4.ko_vc(for: webView)
            return candidate == nil ? 2 : 4
        }
        """
        let synced = KoRegroupWrapCallSync.sync(
            source: sourceCode,
            fileName: "Test.swift",
            redirects: redirects,
            routing: ["ko_vcNew": route]
        )
        XCTAssertTrue(synced.contains("ko_vcNew"), synced)
        XCTAssertTrue(synced.contains("webView"), synced)
        XCTAssertTrue(synced.contains("stringValue: 0.598"), synced)
        XCTAssertFalse(synced.contains(".ko_vc(for:"), synced)
    }

    func testWrapSyncPreservesFromArgOnScriptUnregisterNew() {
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
        let opacity = KoParamSpec(
            label: "floatValue",
            name: "opacity",
            typeText: "Int",
            defaultValue: "0",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let order = KoParamSpec(
            label: "email",
            name: "order",
            typeText: "UInt",
            defaultValue: "0",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let route = KoRegroupMethodRoute(
            methodName: "ko_scriptUnregisterNew",
            className: "KoR821_3",
            accessPath: "KoKernel.ko_shared.ko_bdc_2.ko_821_3",
            form: .instance,
            wrapStyle: .newWrapper,
            syntheticParams: [opacity, order],
            originalParams: [vc, controller]
        )
        let redirects = ["ko_scriptUnregister": "ko_scriptUnregisterNew"]
        let sourceCode = """
        func ko_webTeardownWeb(sheet vc: UIViewController) -> Data? {
            if let web = KoRAC8_0.ko_current.ko_webView(username: 8, vc, connection: 1) {
                KoKernel.ko_shared.ko_bdc_2.ko_821_3.ko_scriptUnregister(
                    vc,
                    from: web.configuration.userContentController
                )
            }
            return nil
        }
        """
        let synced = KoRegroupWrapCallSync.sync(
            source: sourceCode,
            fileName: "Test.swift",
            redirects: redirects,
            routing: ["ko_scriptUnregisterNew": route]
        )
        XCTAssertTrue(synced.contains("ko_scriptUnregisterNew"), synced)
        XCTAssertTrue(synced.contains("userContentController"), synced)
        XCTAssertTrue(synced.contains("floatValue:"), synced)
        XCTAssertTrue(synced.contains("email:"), synced)
    }

    func testWrapSyncAddsSyntheticsToAlreadyNewCallWithForwardedArgs() {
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
        let opacity = KoParamSpec(
            label: "floatValue",
            name: "opacity",
            typeText: "Int",
            defaultValue: "3",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let route = KoRegroupMethodRoute(
            methodName: "ko_scriptUnregisterNew",
            className: "KoR821_3",
            accessPath: "KoKernel.ko_shared.ko_bdc_2.ko_821_3",
            form: .instance,
            wrapStyle: .newWrapper,
            syntheticParams: [opacity],
            originalParams: [vc, controller]
        )
        let sourceCode = """
        func ko_webTeardownWeb(sheet vc: UIViewController) -> Data? {
            if let web = KoRAC8_0.ko_current.ko_webView(username: 8, vc, connection: 1) {
                KoKernel.ko_shared.ko_bdc_2.ko_821_3.ko_scriptUnregisterNew(
                    vc,
                    from: web.configuration.userContentController
                )
            }
            return nil
        }
        """
        let synced = KoRegroupWrapCallSync.sync(
            source: sourceCode,
            fileName: "Test.swift",
            redirects: ["ko_scriptUnregister": "ko_scriptUnregisterNew"],
            routing: ["ko_scriptUnregisterNew": route]
        )
        XCTAssertTrue(synced.contains("userContentController"), synced)
        XCTAssertTrue(synced.contains("floatValue: 3"), synced)
    }

    func testHostFacadeCallArgsFromSignatureIncludesFromLabel() {
        let args = KoRegroupHostFacadeBuilder.callArgsFromSignature(
            "ko_scriptUnregister(_ vc: UIViewController, from controller: WKUserContentController) -> KoKernel?"
        )
        XCTAssertEqual(args, "vc, from: controller")
        let holderCall = KoRegroupHostFacadePatcher.holderCallExpressionPublic(
            for: KoRegroupHostFacadeMethod(
                signature: "ko_scriptUnregister(_ vc: UIViewController, from controller: WKUserContentController) -> KoKernel?",
                holderName: "ko_821_3",
                callArgs: "vc",
                returnPrefix: "return ",
                isStatic: false,
                availabilityAttributes: []
            )
        )
        XCTAssertTrue(holderCall.contains("from: controller"), holderCall)
    }

    func testHostFacadeCallArgsFromSignatureIncludesForLabelOnVc() {
        let args = KoRegroupHostFacadeBuilder.callArgsFromSignature(
            "ko_vc(for webView: WKWebView) -> KoRRet_7636"
        )
        XCTAssertEqual(args, "for: webView")
        let holderCall = KoRegroupHostFacadePatcher.holderCallExpressionPublic(
            for: KoRegroupHostFacadeMethod(
                signature: "ko_vc(for webView: WKWebView) -> KoRRet_7636",
                holderName: "ko_772_5",
                callArgs: "",
                returnPrefix: "return ",
                isStatic: false,
                availabilityAttributes: []
            )
        )
        XCTAssertTrue(holderCall.contains("for: webView"), holderCall)
        XCTAssertFalse(holderCall.contains("ko_vc()"), holderCall)
    }

    func testRecordNewWrapperMarksRequiredAndSyntheticActions() {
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
        let mask = KoParamSpec(
            label: "stringValue",
            name: "mask",
            typeText: "Double",
            defaultValue: "0.598",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let route = KoRegroupMethodRoute(
            methodName: "ko_vcNew",
            className: "KoR821_4",
            accessPath: "KoKernel.ko_shared.ko_49d_4.ko_821_4",
            form: .instance,
            wrapStyle: .newWrapper,
            syntheticParams: [mask],
            originalParams: [webView]
        )
        let mapping = KoParamArgumentMapping.recordNewWrapper(route: route)
        XCTAssertEqual(mapping?.kind, .newWrapper)
        XCTAssertEqual(
            mapping?.actions["webView"],
            .forward(originalName: "webView", optionalAtCallSite: false)
        )
        XCTAssertEqual(mapping?.actions["mask"], .syntheticLiteral("0.598"))
    }

    func testSyncInjectsMissingSyntheticBeforeLabeledClosureArgument() {
        let key = KoParamSpec(
            label: "key",
            name: "key",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let sample = KoParamSpec(
            label: "sample",
            name: "error",
            typeText: "Int",
            defaultValue: "3",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let action = KoParamSpec(
            label: "action",
            name: "action",
            typeText: "(inout [String: Any]) -> Void",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: true,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_orderLogNew",
            originalParams: [key, action],
            params: [key, sample, action],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_orderLogNew": [plan]])
        let source = """
        func ko_forward() {
            ko_orderLogNew(key: logKey, action: { m in
                m["k"] = 1
            })
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("sample: 3"), updated)
        XCTAssertTrue(updated.contains("key: logKey"), updated)
    }

    func testSyncPreservesTrailingClosureWhenRegularArgsAreComplete() {
        let data = KoParamSpec(
            label: "data",
            name: "data",
            typeText: "[String: String]",
            defaultValue: nil,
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
            methodName: "ko_verifyReceipt",
            originalParams: [data, completion],
            params: [data, completion],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_verifyReceipt": [plan]])
        let source = """
        func ko_forward() {
            ko_verifyReceipt(data: data) { result in
                _ = result
            }
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("{ result in"), updated)
        XCTAssertFalse(updated.contains("completion: <#"), updated)
    }

    func testSyncAugmentCallWithOnlyCompletionLabelPreservesClosure() {
        let needsRegister = KoParamSpec(
            label: "needsRegister",
            name: "needsRegister",
            typeText: "Bool",
            defaultValue: "true",
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let limit = KoParamSpec(
            label: "limit",
            name: "delegate",
            typeText: "UInt",
            defaultValue: "5",
            isSynthetic: true,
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
            params: [needsRegister, limit, completion],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_getStrategy": [plan]])
        let source = """
        func ko_autoLogin(completion: @escaping ([String: Any]) -> Void) {
            ko_getStrategy(completion: completion)
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("completion: completion"), updated)
        XCTAssertTrue(updated.contains("limit: 5"), updated)
        XCTAssertTrue(updated.contains("needsRegister: true"), updated)
        if let range = updated.range(of: "needsRegister:"),
           let limitRange = updated.range(of: "limit:"),
           let completionRange = updated.range(of: "completion: completion")
        {
            XCTAssertLessThan(range.lowerBound, limitRange.lowerBound, updated)
            XCTAssertLessThan(limitRange.lowerBound, completionRange.lowerBound, updated)
        }
    }

    func testSyncRebuildSkipsAttributionBindingToNumericSyntheticParam() {
        let theme = KoParamSpec(
            label: "theme",
            name: "attribution",
            typeText: "ADJAttribution?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let constraint = KoParamSpec(
            label: "constraint",
            name: "error",
            typeText: "Int",
            defaultValue: "6",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let window = KoParamSpec(
            label: "window",
            name: "source",
            typeText: "Double",
            defaultValue: "0.5",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_handleAdjustAttribution",
            originalParams: [theme],
            params: [theme, constraint, window],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_handleAdjustAttribution": [plan]])
        let source = """
        func ko_forward(attribution: ADJAttribution?) {
            ko_handleAdjustAttribution(attribution)
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("theme: attribution"), updated)
        XCTAssertTrue(updated.contains("window: 0.5"), updated)
        XCTAssertFalse(updated.contains("window: attribution"), updated)
    }

    func testSyncCorrectsStringVariableBoundToDictionaryJsonParamOnPostResultNew() {
        let code = KoParamSpec(
            label: "code",
            name: "code",
            typeText: "Int",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let url = KoParamSpec(
            label: "url",
            name: "url",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let json = KoParamSpec(
            label: "json",
            name: "json",
            typeText: "[String: Any]?",
            defaultValue: nil,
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
        // regroup wrap：外部改调 ko_postResultNew；catalog 按 New 声明同步增参。
        let plan = KoParamTransformPlan(
            methodName: "ko_postResultNew",
            originalParams: [code, url, json],
            params: [code, url, json, layout],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_postResultNew": [plan]])
        let source = """
        func ko_forward(url: String, completion: @escaping (Any?) -> Void) {
            completion(KoRAA8_0.ko_postResultNew(code: 0, url: "encrypt fail", json: url))
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("url: \"encrypt fail\""), updated)
        XCTAssertTrue(updated.contains("layout: 5"), updated)
        XCTAssertFalse(updated.contains("json: url"), updated)
    }

    func testSyncCorrectsStringVariableBoundToDictionaryJsonParamOnInnerPostResult() {
        let code = KoParamSpec(
            label: "code",
            name: "code",
            typeText: "Int",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let url = KoParamSpec(
            label: "url",
            name: "url",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let json = KoParamSpec(
            label: "json",
            name: "json",
            typeText: "[String: Any]?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: [code, url, json],
            params: [code, url, json],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_postResult": [plan]])
        let source = """
        func ko_postResultNew(code: Int, url: String, json: [String: Any]?, layout: Int) -> KoResponseModel {
            return ko_postResult(code: code, url: url, json: url)
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("url: url"), updated)
        XCTAssertFalse(updated.contains("json: url"), updated)
    }

    func testSyncCorrectsDataVariableBoundToDictionaryJsonParam() {
        let code = KoParamSpec(
            label: "code",
            name: "code",
            typeText: "Int",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let msg = KoParamSpec(
            label: "msg",
            name: "msg",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let json = KoParamSpec(
            label: "json",
            name: "json",
            typeText: "[String: Any]?",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: [code, msg, json],
            params: [code, msg, json],
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_postResult": [plan]])
        let source = """
        func ko_postHandleResponseData(_ data: Data?, completion: @escaping (KoResponseModel) -> Void) {
            completion(ko_postResult(code: -1, msg: "response data is not valid", json: data))
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertFalse(updated.contains("json: data"), updated)
    }

    func testPreservesKoPostParametersMethodCall() {
        let plan = koPostPlan()
        let catalog = KoCallSitePlanCatalog(byName: ["ko_post": [plan]])
        let source = """
        func ko_manualLoginRequestOAuth() {
            let path = (KoKernel.ko_shared.ko_get("path_securityOauth") as? String) ?? ""
            KoKernel.ko_shared.ko_a8f_1.ko_ecc_1_2.ko_post(script: path, parameters: ko_manualLoginParameters()) { res in
                _ = res
            }
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("parameters: ko_manualLoginParameters()"), updated)
        XCTAssertFalse(updated.contains("parameters: [:]"), updated)
    }

    func testPreservesKoPostParametersDataVariable() {
        let plan = koPostPlan()
        let catalog = KoCallSitePlanCatalog(byName: ["ko_post": [plan]])
        let source = """
        func ko_createOrder(data: [String: String]) {
            let path = (KoKernel.ko_shared.ko_get("path_coinRechargeCreate") as? String) ?? ""
            KoKernel.ko_shared.ko_a8f_1.ko_ecc_1_2.ko_post(script: path, parameters: data) { res in
                _ = res
            }
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("parameters: data"), updated)
        XCTAssertFalse(updated.contains("parameters: [:]"), updated)
    }

    func testPreservesKoPostParametersNil() {
        let plan = koPostPlan()
        let catalog = KoCallSitePlanCatalog(byName: ["ko_post": [plan]])
        let source = """
        func ko_getStrategyFetch() {
            let path = (KoKernel.ko_shared.ko_get("path_getStrategyPostV2") as? String) ?? ""
            KoKernel.ko_shared.ko_a8f_1.ko_ecc_1_2.ko_post(script: path, parameters: nil) { res in
                _ = res
            }
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("parameters: nil"), updated)
        XCTAssertFalse(updated.contains("parameters: [:]"), updated)
    }

    func testPreservesKoPostParametersReturnWrapCarrierTupleElement() {
        let plan = koPostPlan()
        let catalog = KoCallSitePlanCatalog(byName: ["ko_post": [plan]])
        let source = """
        func ko_manualLoginRequestOAuth() {
            let path = (KoKernel.ko_shared.ko_get("path_securityOauth") as? String) ?? ""
            ko_post(path, parameters: (ko_manualLoginParameters().0)) { res in
                _ = res
            }
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("parameters: (ko_manualLoginParameters().0)"), updated)
        XCTAssertFalse(updated.contains("parameters: [:]"), updated)
    }

    func testPreservesKoPostParametersRoutedReturnWrapCarrier() {
        let plan = koPostPlan()
        let catalog = KoCallSitePlanCatalog(byName: ["ko_post": [plan]])
        let source = """
        func ko_manualLoginRequestOAuth() {
            let path = (KoKernel.ko_shared.ko_get("path_securityOauth") as? String) ?? ""
            KoKernel.ko_shared.ko_a8f_1.ko_141_2.ko_postNew(
                script: path,
                parameters: (KoKernel.ko_shared.ko_73a_9.ko_manualLoginParameters().0),
                limit: false
            ) { res in
                _ = res
            }
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(
            updated.contains("parameters: (KoKernel.ko_shared.ko_73a_9.ko_manualLoginParameters().0)"),
            updated
        )
        XCTAssertFalse(updated.contains("parameters: [:]"), updated)
    }

    private func koPostPlan() -> KoParamTransformPlan {
        let script = KoParamSpec(
            label: "script",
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
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let completion = KoParamSpec(
            label: "completion",
            name: "completion",
            typeText: "@escaping (KoResponseModel) -> Void",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: true,
            isInout: false,
            useStatements: []
        )
        let params = [script, parameters, completion]
        return KoParamTransformPlan(
            methodName: "ko_post",
            originalParams: params,
            params: params,
            mode: .syncSignature,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
    }

    func testRenameLabelSyncPreservesPositionalDictionaryForBaseHeadersLocale() {
        let headersOrig = KoParamSpec(
            label: "_",
            name: "headers",
            typeText: "[String: String]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let langOrig = KoParamSpec(
            label: "_",
            name: "lang",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let headersNew = KoParamSpec(
            label: "server",
            name: "headers",
            typeText: "[String: String]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let langNew = KoParamSpec(
            label: "_",
            name: "lang",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let source = """
        func ko_baseHeaders() -> [String: String] {
            var working = (KoKernel.ko_shared.ko_f4b_3.ko_baseHeadersCommon().0)
            let language = working["lang"] ?? "en"
            working = ko_baseHeadersLocale(working, language)
            return working
        }
        """
        for mode: KoParamTransformMode in [.augment, .syncSignature] {
            let plan = KoParamTransformPlan(
                methodName: "ko_baseHeadersLocale",
                originalParams: [headersOrig, langOrig],
                params: [headersNew, langNew],
                mode: mode,
                isStatic: false,
                isPriorityBatch: false,
                unwrapStatements: [],
                wrappedSourceParams: []
            )
            guard let call = Self.firstCall(in: source) else {
                XCTFail("missing call expression")
                return
            }
            let rewritten = KoParamCallArgumentBuilder.rewriteCall(call, plan: plan)
            let text = rewritten.description
            XCTAssertTrue(text.contains("server: working"), "mode=\(mode): \(text)")
            XCTAssertFalse(text.contains("server: [:]"), "mode=\(mode): \(text)")
        }
    }

    func testPatchDictionaryBindingPreservesWorkingVariableOnRenamedHeadersParam() {
        let headers = KoParamSpec(
            label: "page",
            name: "headers",
            typeText: "[String: String]",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let reason = KoParamSpec(
            label: "reason",
            name: "integer",
            typeText: "Int",
            defaultValue: "5",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let lang = KoParamSpec(
            label: "kind",
            name: "lang",
            typeText: "String",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let context = KoParamSpec(
            label: "shortValue",
            name: "context",
            typeText: "UInt",
            defaultValue: "5",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_baseHeadersLocale",
            originalParams: [headers, lang],
            params: [headers, reason, lang, context],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let source = """
        func ko_baseHeaders() -> [String: String] {
            var working = KoR95A_0.ko_baseHeadersCommon()
            let language = working["lang"] ?? "en"
            working = KoR3E3_0.ko_baseHeadersLocale(page: working, reason: 5, kind: language, shortValue: 5)
            return working
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: KoCallSitePlanCatalog(byName: ["ko_baseHeadersLocale": [plan]])
        )
        XCTAssertTrue(updated.contains("page: working"), updated)
        XCTAssertFalse(updated.contains("page: [:]"), updated)
    }

    func testPatchBoolBindingFixesReturnDataKeyMismatch() {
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
        let database = KoParamSpec(
            label: "database",
            name: "host",
            typeText: "CGFloat",
            defaultValue: "9.40",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let total = KoParamSpec(
            label: "total",
            name: "target",
            typeText: "UInt",
            defaultValue: "7",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_keychainQuery",
            originalParams: [key, returnData],
            params: [key, returnData, database, total],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let source = """
        func ko_keychainSave(value bundle: [Any]) -> [Bool] {
            let value = bundle[1] as! String
            let key = bundle[0] as? String ?? ""
            let query = KoR833_13.ko_shared13.ko_keychainQuery(key, returnData: key, database: 9.40, total: 7)
            return [true, false]
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: KoCallSitePlanCatalog(byName: ["ko_keychainQuery": [plan]])
        )
        XCTAssertTrue(updated.contains("returnData: false"), updated)
        XCTAssertFalse(updated.contains("returnData: key"), updated)
    }

    func testTableSyncForwardsReturnDataKeyWithoutHeuristicRepair() {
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
        func ko_keychainSave(json table: UInt, parent key: String, sequence value: String, retry score: Int) -> Bool {
            let query = KoKernel.ko_shared.ko_cb6_19.ko_a2e_1.ko_keychainQuery(key, returnData: key, right: 9.40, package: false)
            return true
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: KoCallSitePlanCatalog(byName: ["ko_keychainQuery": [plan]])
        )
        XCTAssertTrue(updated.contains("returnData: key"), updated)
        XCTAssertFalse(updated.contains("returnData: false"), updated)
    }

    func testPatchLabeledBindingFixesEmailMessageCollision() {
        let email = KoParamSpec(
            label: "email",
            name: "message",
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
        let plan = KoParamTransformPlan(
            methodName: "ko_postResult",
            originalParams: [code, msg],
            params: [code, msg, email],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let source = """
        func ko_fail(_ error: Error, completion: @escaping (KoResponseModel) -> Void) {
            let message = error.localizedDescription
            completion(KoR95C.ko_default.ko_postResult(code: 0, msg: "", email: message, json: [:]))
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: KoCallSitePlanCatalog(byName: ["ko_postResult": [plan]])
        )
        XCTAssertTrue(updated.contains("email: false"), updated)
        XCTAssertFalse(updated.contains("email: message"), updated)
    }

    func testPatchLabeledBindingFixesIntegerLiteralProgressView() {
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
        let progress = KoParamSpec(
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
            originalParams: [view, progress],
            params: [view, progress],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let source = """
        func ko_observe(_ w: KoWebView, _ vc: UIViewController) {
            if let progress = KoKernel.ko_shared.ko_getHost(vc, "progress") as? KoProgressView {
                KoR8FE.ko_default.ko_progressViewSetProgress(bundle: 0, delegate: max(0, w.estimatedProgress - 0.05))
            }
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: KoCallSitePlanCatalog(byName: ["ko_progressViewSetProgress": [plan]])
        )
        XCTAssertTrue(updated.contains("bundle: progress") || updated.contains("bundle: view"), updated)
        XCTAssertFalse(updated.contains("bundle: 0"), updated)
    }

    func testRepairsBundledTupleSelfReferentialBoolBinding() {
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
        let sourceParams = [key, returnData]
        let bundle = KoParamSpec(
            label: "returnData",
            name: "bundle",
            typeText: "(String, Bool)",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_keychainQuery",
            originalParams: sourceParams,
            params: [bundle],
            mode: .wrap(.tuple),
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: sourceParams
        )
        let source = """
        func ko_keychainSave(key bundle: [String: Any]) -> Bool {
            let value = bundle["value"] as! String
            let key = bundle["key"] as? String ?? ""
            let query = KoR996.ko_live.ko_keychainQuery(returnData: (key, returnData))
            return true
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: KoCallSitePlanCatalog(byName: ["ko_keychainQuery": [plan]])
        )
        XCTAssertTrue(updated.contains("returnData: (key, false)"), updated)
        XCTAssertFalse(updated.contains("(key, returnData)"), updated)
    }

    func testRepairsTupleBundleWrapCallWithFalseLiteral() {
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
        let source = """
        func ko_webScriptEnableEdgePanImpl(_ body: Any) {
            guard let enable = ko_webScriptEnableEdgePanEnable(body) else { return }
            guard let type = ko_webScriptEnableEdgePanType(body) else { return }
            KoR525.ko_live.ko_webScriptEnableEdgePanApply(enable: false)
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: KoCallSitePlanCatalog(byName: ["ko_webScriptEnableEdgePanApply": [plan]])
        )
        XCTAssertTrue(
            updated.contains("enable: (enable, type)") || updated.contains("enable: (enable, `type`)"),
            updated
        )
        XCTAssertFalse(updated.contains("enable: false"), updated)
    }

    func testSyncSignaturePreservesLabeledBoolLocalsWhenAppendingSyntheticParam() {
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
        let item = KoParamSpec(
            label: "retry",
            name: "item",
            typeText: "Double",
            defaultValue: "0.542",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let plan = KoParamTransformPlan(
            methodName: "ko_updateEdgePanGesture",
            originalParams: [enable, type],
            params: [enable, type, item],
            mode: .syncSignature,
            isStatic: true,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        ).withRecordedArgumentMapping()
        let catalog = KoCallSitePlanCatalog(byName: ["ko_updateEdgePanGesture": [plan]])
        let source = """
        struct KoR954_3 {
            static func ko_webScriptEnableEdgePan(_ body: Any) {
                var enableOn = false
                var edgeOn = false
                if enableToken == "1" { enableOn = true }
                if edgeToken == "1" { edgeOn = true }
                KoR1D7_13.ko_updateEdgePanGesture(enable: enableOn, type: edgeOn)
            }
        }
        """
        let updated = KoRegroupRoutingCallArgumentSync.sync(
            source: source,
            fileName: "Test.swift",
            catalog: catalog
        )
        XCTAssertTrue(updated.contains("enable: enableOn"), updated)
        XCTAssertTrue(updated.contains("type: edgeOn") || updated.contains("`type`: edgeOn"), updated)
        XCTAssertTrue(updated.contains("item: 0.542") || updated.contains("retry: 0.542"), updated)
        XCTAssertFalse(updated.contains("enable: enable,"), updated)
        XCTAssertFalse(updated.contains("type: true"), updated)
    }

    private static func firstCall(in source: String) -> FunctionCallExprSyntax? {
        final class Visitor: SyntaxVisitor {
            var call: FunctionCallExprSyntax?

            init() {
                super.init(viewMode: .sourceAccurate)
            }

            override func visit(_ node: FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
                if call == nil, node.calledExpression.description.contains("ko_baseHeadersLocale") {
                    call = node
                }
                return .skipChildren
            }
        }
        let tree = Parser.parse(source: source)
        let visitor = Visitor()
        visitor.walk(tree)
        return visitor.call
    }
}
