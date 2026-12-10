import XCTest
@testable import KoAst

final class RegroupKernelStorageCallTests: XCTestCase {
    func testMovedMethodBodyUsesHostKernelRefForKoSet() {
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoREB0_8",
            fileName: "KoREB0_8.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "",
            koKernelPropertyName: "ko_ref",
            initParamName: "queue",
            koKernelHolderName: nil,
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_set": KoRegroupMethodRoute(
                methodName: "ko_set",
                className: "KoKernel",
                accessPath: "KoKernel.ko_shared",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
            "ko_get": KoRegroupMethodRoute(
                methodName: "ko_get",
                className: "KoKernel",
                accessPath: "KoKernel.ko_shared",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
        ]
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 1,
            layer: 1,
            classCount: 1,
            classes: [classPlan],
            methodRouting: routing,
            objcMethodRouting: [:],
            delegateClasses: [],
            anchorMethods: ["ko_set", "ko_get"],
            containerPatches: [],
            hostFacadePatches: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_webBindCallback",
            classPlan: classPlan,
            routing: routing,
            anchorMethods: regroupPlan.anchorMethods,
            regroupPlan: regroupPlan
        )

        let bindBody = """
        ko_set("onSimpleWebShow") { [weak self, weak vc] show in
            guard let self, let vc else { return }
        }
        """
        let bindRewritten = KoRegroupBodySyntaxPipeline.rewrite(body: bindBody, context: context)
        XCTAssertTrue(bindRewritten.contains("self.ko_ref.ko_set("), bindRewritten)
        XCTAssertFalse(bindRewritten.contains("KoKernel.ko_shared.ko_set("), bindRewritten)

        let getBody = """
        (ko_get("onSimpleWebShow") as? ((Bool) -> Void))?(visible)
        """
        let getRewritten = KoRegroupBodySyntaxPipeline.rewrite(body: getBody, context: context)
        XCTAssertTrue(getRewritten.contains("self.ko_ref.ko_get("), getRewritten)
        XCTAssertFalse(getRewritten.contains("KoKernel.ko_shared.ko_get("), getRewritten)
    }

    func testKoSetClosureGetsBoolAnnotationFromKoGetCastInClass() {
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoREB0_8",
            fileName: "KoREB0_8.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "",
            koKernelPropertyName: "ko_ref",
            initParamName: "queue",
            koKernelHolderName: nil,
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [
                KoRegroupMethodPlan(
                    method: KoRegroupExtractedMethod(
                        name: "ko_webVisible",
                        uniqueKey: "ko_webVisible",
                        file: "KoWebSetup.swift",
                        sourceText: "",
                        signatureText: "",
                        bodyText: """
                        (ko_get("onSimpleWebShow") as? ((Bool) -> Void))?(visible)
                        """,
                        params: [],
                        returnTypeText: nil,
                        localNames: [],
                        isProtocolRequirement: false,
                        protocolName: nil,
                        needsKernelInstance: true,
                        hasObjcAttribute: false,
                        availabilityAttributes: [],
                        isOverride: false,
                        extendedType: "KoKernel",
                        inExtension: true
                    ),
                    classIndex: 0,
                    wrapStyle: .direct,
                    syntheticParams: [],
                    comment: nil
                ),
            ],
            imports: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_webBindCallback",
            classPlan: classPlan,
            routing: [:],
            anchorMethods: [],
            regroupPlan: KoRegroupPlan(
                seedLabel: "test",
                seedValue: 1,
                layer: 1,
                classCount: 1,
                classes: [classPlan],
                methodRouting: [:],
                objcMethodRouting: [:],
                delegateClasses: [],
                anchorMethods: [],
                containerPatches: [],
                hostFacadePatches: []
            )
        )
        let bindBody = """
        ko_set("onSimpleWebShow") { [weak self, weak vc] show in
            guard let self, let vc else { return }
        }
        """
        let rewritten = KoRegroupBodySyntaxPipeline.rewrite(body: bindBody, context: context)
        XCTAssertTrue(rewritten.contains("(show: Bool)"), rewritten)
        XCTAssertTrue(rewritten.contains("[weak self, weak vc]"), rewritten)
    }

    func testKoSetClosureTypingPreservesCaptureListStandalone() {
        let typed = KoRegroupKoSetClosureTyping.apply(
            to: """
            ko_set("onSimpleWebShow") { [weak self, weak vc] show in
                guard let self, let vc else { return }
            }
            """,
            keyTypes: ["onSimpleWebShow": "Bool"]
        )
        XCTAssertTrue(typed.contains("[weak self, weak vc] (show: Bool)"), typed)
    }

    func testKoSetClosureTypingRestoresCaptureWhenGuardOrphaned() {
        let typed = KoRegroupKoSetClosureTyping.apply(
            to: """
            ko_set("onSimpleWebShow") { (show: Bool) in
                guard let self, let vc else { return }
            }
            """,
            keyTypes: [:]
        )
        XCTAssertTrue(typed.contains("[weak self, weak vc] (show: Bool)"), typed)
    }

    func testNestedLayer2StorageCallUsesNestedKernelPropertyNotHost() {
        let host = KoRegroupHostContext(
            className: "KoR0DC_0",
            fileName: "KoR0DC_0.swift",
            form: .instance,
            singletonName: nil,
            kernelHolderName: "ko_0dc_0",
            kernelPropertyName: "ko_bridge",
            kernelInitParamName: "bundle"
        )
        let classPlan = KoRegroupClassPlan(
            index: 1,
            className: "KoR9E6_0",
            fileName: "KoR0DC_0.swift",
            typeKind: .struct,
            form: .instance,
            koSingletonName: "",
            koKernelPropertyName: "ko_root",
            initParamName: "parent",
            koKernelHolderName: "ko_9e6_0",
            hostContainer: host,
            visibility: .internal,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_getHost": KoRegroupMethodRoute(
                methodName: "ko_getHost",
                className: "KoR9E6_0",
                accessPath: "KoKernel.ko_shared.ko_0dc_0.ko_9e6_0",
                form: .instance,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
        ]
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 1,
            layer: 2,
            classCount: 1,
            classes: [classPlan],
            methodRouting: routing,
            objcMethodRouting: [:],
            delegateClasses: [],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let rewritten = KoRegroupBodyRewriter.rewrite(
            body: "return ko_getHost(self.ko_bridge, key)",
            methodName: "ko_get",
            classPlan: classPlan,
            routing: routing,
            anchorMethods: [],
            regroupPlan: regroupPlan
        )
        XCTAssertFalse(rewritten.contains("self.ko_bridge"), rewritten)
        XCTAssertTrue(rewritten.contains("self.ko_root"), rewritten)

        let closureArgument = KoRegroupKernelStorageSyntaxRewriter.rewrite(
            body: "consume(self!.ko_bridge)",
            classPlan: classPlan
        )
        XCTAssertTrue(closureArgument.contains("consume(self!.ko_root)"), closureArgument)
        XCTAssertFalse(closureArgument.contains("self!.ko_bridge"), closureArgument)
    }

    func testStaticMethodBodyStillUsesKoSharedForKoSet() {
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoRStatic",
            fileName: "KoRStatic.swift",
            typeKind: .struct,
            form: .staticMethods,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_kernel",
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
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_set": KoRegroupMethodRoute(
                methodName: "ko_set",
                className: "KoKernel",
                accessPath: "KoKernel.ko_shared",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
        ]
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 1,
            layer: 1,
            classCount: 1,
            classes: [classPlan],
            methodRouting: routing,
            objcMethodRouting: [:],
            delegateClasses: [],
            anchorMethods: ["ko_set"],
            containerPatches: [],
            hostFacadePatches: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_forward",
            classPlan: classPlan,
            routing: routing,
            anchorMethods: regroupPlan.anchorMethods,
            regroupPlan: regroupPlan
        )

        let body = """
        ko_set("key", nil)
        """
        let rewritten = KoRegroupBodySyntaxPipeline.rewrite(body: body, context: context)
        XCTAssertTrue(rewritten.contains("KoKernel.ko_shared.ko_set("), rewritten)
    }

    func testSelfAliasRoutesKernelPropertyThroughHub() {
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoR3F9_0",
            fileName: "KoR3F9_0.swift",
            typeKind: .class,
            form: .singleton,
            koSingletonName: "ko_active",
            koKernelPropertyName: "ko_hub",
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
        let body = """
        let kernel = self
        return objc_getAssociatedObject(host, kernel.ko_ctxKey) as? NSMutableDictionary
        """
        let rewritten = KoRegroupKernelStorageSyntaxRewriter.rewrite(body: body, classPlan: classPlan)
        XCTAssertTrue(rewritten.contains("kernel.ko_hub.ko_ctxKey"), rewritten)
        XCTAssertFalse(rewritten.contains("kernel.ko_ctxKey"), rewritten)
    }

    func testSelfAliasRoutesKoSetHostThroughHub() {
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoR7BD_0",
            fileName: "KoR7BD_0.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "",
            koKernelPropertyName: "ko_base",
            initParamName: "process",
            koKernelHolderName: nil,
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let body = """
        let kernel = self
        ko_setHost(kernel, "loginVc", vc)
        """
        let rewritten = KoRegroupKernelStorageSyntaxRewriter.rewrite(body: body, classPlan: classPlan)
        XCTAssertTrue(rewritten.contains("ko_setHost(self.ko_base, \"loginVc\", vc)"), rewritten)
        XCTAssertFalse(rewritten.contains("ko_setHost(kernel,"), rewritten)
    }

    func testTupleWithoutCastRoutesKoGetHostFirstArgToHub() {
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoRAE2_0",
            fileName: "KoRFEF_0.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "",
            koKernelPropertyName: "ko_ctx",
            initParamName: "runtime",
            koKernelHolderName: nil,
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let body = """
        let lookup = (self, key)
        return ko_getHost(lookup.0, lookup.1)
        """
        let rewritten = KoRegroupKernelStorageSyntaxRewriter.rewrite(body: body, classPlan: classPlan)
        XCTAssertTrue(rewritten.contains("ko_getHost(self.ko_ctx, lookup.1)"), rewritten)
        XCTAssertFalse(rewritten.contains("ko_getHost(lookup.0"), rewritten)
    }

    func testTupleIndirectionRoutesKoGetHostFirstArgToHub() {
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoRAE2_0",
            fileName: "KoRFEF_0.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "",
            koKernelPropertyName: "ko_ctx",
            initParamName: "runtime",
            koKernelHolderName: nil,
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let body = """
        let lookup = (self as Any, key)
        return ko_getHost(lookup.0, lookup.1)
        """
        let rewritten = KoRegroupKernelStorageSyntaxRewriter.rewrite(body: body, classPlan: classPlan)
        XCTAssertTrue(rewritten.contains("ko_getHost(self.ko_ctx, lookup.1)"), rewritten)
        XCTAssertFalse(rewritten.contains("ko_getHost(lookup.0"), rewritten)
    }

    func testTupleArrayIndirectionRoutesKoSetHostFirstArgToHub() {
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoRFEF_0",
            fileName: "KoRFEF_0.swift",
            typeKind: .class,
            form: .singleton,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_bridge",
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
        let body = """
        let writes: [(Any, String, Any?)] = [(self, key, value)]
        for entry in writes {
            ko_setHost(entry.0, entry.1, entry.2)
        }
        """
        let rewritten = KoRegroupKernelStorageSyntaxRewriter.rewrite(body: body, classPlan: classPlan)
        XCTAssertTrue(rewritten.contains("ko_setHost(self.ko_bridge, entry.1, entry.2)"), rewritten)
        XCTAssertFalse(rewritten.contains("ko_setHost(entry.0"), rewritten)
    }

    func testLocalClosureKoKernelArgumentUsesInstanceHostKernel() {
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoRHost",
            fileName: "KoRHost.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "",
            koKernelPropertyName: "ko_ref",
            initParamName: "kernel",
            koKernelHolderName: nil,
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let rewritten = KoRegroupKernelStorageSyntaxRewriter.rewrite(
            body: """
            ko_set("onSimpleWebShow") { [weak self, weak vc] show in
                let execWork = { (actor: KoKernel, host: UIViewController, visible: Bool) in
                    actor.ko_webEval(host, "\\(visible)", completion: nil)
                }
                execWork(self!, vc!, show)
            }
            """,
            classPlan: classPlan
        )
        XCTAssertTrue(rewritten.contains("execWork(self!.ko_ref, vc!, show)"), rewritten)
        XCTAssertFalse(rewritten.contains("execWork(self!, vc!, show)"), rewritten)
    }

    func testLocalClosureKoKernelArgumentUsesSharedKernelForStaticHost() {
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoRStatic",
            fileName: "KoRStatic.swift",
            typeKind: .struct,
            form: .staticMethods,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_kernel",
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
        let rewritten = KoRegroupKernelStorageSyntaxRewriter.rewrite(
            body: """
            let execWork = { (actor: KoKernel, visible: Bool) in
                actor.ko_flag("visible", visible)
            }
            execWork(self!, show)
            """,
            classPlan: classPlan
        )
        XCTAssertTrue(rewritten.contains("execWork(KoKernel.ko_shared, show)"), rewritten)
        XCTAssertFalse(rewritten.contains("execWork(self!, show)"), rewritten)
    }

    func testBodyContextUsesLayer2ClassInsteadOfFacadeClass() {
        let method = KoRegroupExtractedMethod(
            name: "ko_webBindCallback",
            uniqueKey: "ko_webBindCallback",
            file: "KoWebSetup.swift",
            sourceText: "",
            signatureText: "()",
            bodyText: "",
            params: [],
            returnTypeText: nil,
            localNames: [],
            isProtocolRequirement: false,
            protocolName: nil,
            needsKernelInstance: true,
            hasObjcAttribute: false,
            availabilityAttributes: [],
            isOverride: false,
            extendedType: "KoKernel",
            inExtension: true
        )
        let methodPlan = KoRegroupMethodPlan(
            method: method,
            classIndex: 1,
            wrapStyle: .direct,
            syntheticParams: [],
            comment: nil
        )
        let facade = KoRegroupClassPlan(
            index: 0,
            className: "KoRFacade",
            fileName: "KoRFacade.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "",
            koKernelPropertyName: "ko_hub",
            initParamName: "phase",
            koKernelHolderName: nil,
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [methodPlan],
            imports: []
        )
        let child = KoRegroupClassPlan(
            index: 1,
            className: "KoRChild",
            fileName: "KoRFacade.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "",
            koKernelPropertyName: "ko_root",
            initParamName: "kernel",
            koKernelHolderName: nil,
            hostContainer: KoRegroupHostContext(
                className: facade.className,
                fileName: facade.fileName,
                form: facade.form,
                singletonName: nil,
                kernelHolderName: "ko_child",
                kernelPropertyName: facade.koKernelPropertyName,
                kernelInitParamName: facade.initParamName
            ),
            visibility: .internal,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [methodPlan],
            imports: []
        )
        let route = KoRegroupMethodRoute(
            methodName: method.name,
            className: facade.className,
            accessPath: "KoKernel.ko_shared.ko_facade",
            form: .instance,
            wrapStyle: .direct,
            syntheticParams: [],
            originalParams: []
        )
        let routing = [method.name: route]
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 1,
            layer: 2,
            classCount: 2,
            classes: [facade, child],
            methodRouting: routing,
            objcMethodRouting: [:],
            delegateClasses: [],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )

        let context = KoRegroupBodyCallContext(
            methodName: method.name,
            classPlan: facade,
            routing: routing,
            anchorMethods: [],
            regroupPlan: plan
        )
        XCTAssertEqual(context.classPlan.className, child.className)
        XCTAssertEqual(context.sameClassMethods, [method.name])
    }

}
