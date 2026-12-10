import XCTest
@testable import KoAst

final class DelegateSyncTests: XCTestCase {
    func testSyncInSourceRewritesSKPaymentQueueAddSelf() {
        let source = """
        func f() {
            SKPaymentQueue.default().add(self)
        }
        """
        let delegate = KoRegroupDelegateClassPlan(
            className: "KoR993_902",
            fileName: "KoRA52_9.swift",
            protocols: ["SKPaymentTransactionObserver"],
            koSingletonName: "ko_shared902",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_993_902",
            systemMethods: [],
            imports: []
        )
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [delegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let out = KoRegroupDelegateAccess.syncInSource(source, fileName: "Test.swift", plan: plan)
        XCTAssertFalse(out.contains(".add(self)"), out)
        XCTAssertTrue(out.contains("KoKernel.ko_shared.ko_993_902"), out)
    }

    func testSyncInSourceRewritesNavigationDelegateSelf() {
        let source = """
        final class Helper {
            func setup() {
                web.navigationDelegate = self
                web.uiDelegate = self
            }
        }
        """
        let delegate = KoRegroupDelegateClassPlan(
            className: "KoR097_901",
            fileName: "KoR72D_21.swift",
            protocols: ["WKNavigationDelegate", "WKUIDelegate"],
            koSingletonName: "ko_shared901",
            koKernelPropertyName: "ko_host29",
            initParamName: "background",
            koKernelHolderName: "ko_097_901",
            systemMethods: [],
            imports: []
        )
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [delegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let out = KoRegroupDelegateAccess.syncInSource(source, fileName: "Test.swift", plan: plan)
        XCTAssertFalse(out.contains("navigationDelegate = self"), out)
        XCTAssertFalse(out.contains("uiDelegate = self"), out)
        XCTAssertTrue(out.contains("KoKernel.ko_shared.ko_097_901"), out)
    }

    func testSyncInSourceRewritesWrongProtocolDelegateRHS() {
        let source = """
        final class Helper {
            func setup(web: WKWebView, vc: UIViewController, request: SKProductsRequest) {
                web.navigationDelegate = vc
                web.uiDelegate = vc
                request.delegate = vc
            }
        }
        """
        let navDelegate = KoRegroupDelegateClassPlan(
            className: "KoR978_900",
            fileName: "KoR978_900.swift",
            protocols: ["WKNavigationDelegate"],
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_978_900",
            systemMethods: [],
            imports: []
        )
        let uiDelegate = KoRegroupDelegateClassPlan(
            className: "KoR537_904",
            fileName: "KoR537_904.swift",
            protocols: ["WKUIDelegate"],
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_537_904",
            systemMethods: [],
            imports: []
        )
        let productsDelegate = KoRegroupDelegateClassPlan(
            className: "KoR111_1",
            fileName: "KoR111_1.swift",
            protocols: ["SKProductsRequestDelegate"],
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_111_1",
            systemMethods: [],
            imports: []
        )
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 3,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [navDelegate, uiDelegate, productsDelegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let out = KoRegroupDelegateAccess.syncInSource(source, fileName: "Test.swift", plan: plan)
        XCTAssertTrue(out.contains("navigationDelegate = KoKernel.ko_shared.ko_978_900"), out)
        XCTAssertTrue(out.contains("uiDelegate = KoKernel.ko_shared.ko_537_904"), out)
        XCTAssertTrue(out.contains("request.delegate = KoKernel.ko_shared.ko_111_1"), out)
        XCTAssertFalse(out.contains("= vc"), out)
    }

    func testSyncInSourceRewritesAdjustDelegateAndFixesBareKernelShared() {
        let source = """
        func ko_setupAdjust(cfg: ADJConfig?) {
            cfg?.delegate = self
            cfg?.delegate = KoKernel.ko_shared
        }
        """
        let adjustDelegate = KoRegroupDelegateClassPlan(
            className: "KoR0E6_901",
            fileName: "KoR420_15.swift",
            protocols: ["AdjustDelegate", "WKScriptMessageHandler"],
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host17",
            initParamName: "search",
            koKernelHolderName: "ko_0e6_901",
            systemMethods: [],
            imports: []
        )
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [adjustDelegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let out = KoRegroupDelegateAccess.syncInSource(source, fileName: "Test.swift", plan: plan)
        XCTAssertFalse(out.contains("cfg?.delegate = self"), out)
        XCTAssertFalse(
            out.range(of: #"cfg\?\.delegate = KoKernel\.ko_shared(?!\.ko_)"#, options: .regularExpression) != nil,
            out
        )
        XCTAssertTrue(out.contains("KoKernel.ko_shared.ko_0e6_901"), out)
    }

    func testSyncInSourceSkipsNonProtocolDelegateStringProperty() {
        let source = """
        func ko_webSafeAreaInsets() -> KoRRet_46BD {
            var holder = KoRRet_46BD(byte: .zero)
            holder.delegate = "BC"
            holder.space = "D3"
            return holder
        }
        struct KoRRet_46BD {
            var byte: UIEdgeInsets
            var delegate: String = ""
            var space: String = ""
            init(byte: UIEdgeInsets) { self.byte = byte }
        }
        """
        let uiDelegate = KoRegroupDelegateClassPlan(
            className: "KoR537_904",
            fileName: "KoR537_904.swift",
            protocols: ["WKUIDelegate", "SKProductsRequestDelegate"],
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_537_904",
            systemMethods: [],
            imports: []
        )
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [uiDelegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let out = KoRegroupDelegateAccess.syncInSource(source, fileName: "Test.swift", plan: plan)
        XCTAssertTrue(out.contains("holder.delegate = \"BC\""), out)
        XCTAssertFalse(out.contains("ko_537_904"), out)
    }

    func testSyncInSourceRewritesBuiltDelegateInClosureDespiteLaterBuiltShadow() {
        let source = """
        final class KoRA10_1 {
            func ko_iapOrderCreatedFetchProduct(thread order: [String]) {
                let setup = { () -> SKProductsRequest in
                    let sku = order[1]
                    let built = SKProductsRequest(productIdentifiers: [sku])
                    built.delegate = self
                    return built
                }()
                setup.start()
            }
            func ko_webChannelUserScript() {
                var built = ""
                built += "x"
            }
        }
        """
        let productsDelegate = KoRegroupDelegateClassPlan(
            className: "KoR537_904",
            fileName: "KoR537_904.swift",
            protocols: ["SKProductsRequestDelegate"],
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_537_904",
            systemMethods: [],
            imports: []
        )
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [productsDelegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let out = KoRegroupDelegateAccess.syncInSource(source, fileName: "Test.swift", plan: plan)
        XCTAssertTrue(out.contains("built.delegate = KoKernel.ko_shared.ko_537_904"), out)
        XCTAssertFalse(out.contains("built.delegate = self"), out)
        XCTAssertTrue(out.contains("var built = \"\""), out)
    }

    func testSyncInSourceRewritesPendingDelegateFromParameterCopy() {
        let source = """
        final class KoRA10_1 {
            func ko_fetchProductPricesStart(_ request: SKProductsRequest) {
                var pending = request
                pending.delegate = self
                pending.start()
            }
        }
        """
        let productsDelegate = KoRegroupDelegateClassPlan(
            className: "KoR537_904",
            fileName: "KoR537_904.swift",
            protocols: ["SKProductsRequestDelegate"],
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_537_904",
            systemMethods: [],
            imports: []
        )
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [productsDelegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let out = KoRegroupDelegateAccess.syncInSource(source, fileName: "Test.swift", plan: plan)
        XCTAssertTrue(out.contains("pending.delegate = KoKernel.ko_shared.ko_537_904"), out)
        XCTAssertFalse(out.contains("pending.delegate = self"), out)
    }

    func testBodyPipelineRewritesPendingDelegateFromParameterCopy() {
        let body = """
        var pending = request
        pending.delegate = self
        pending.start()
        """
        let productsDelegate = KoRegroupDelegateClassPlan(
            className: "KoR537_904",
            fileName: "KoR537_904.swift",
            protocols: ["SKProductsRequestDelegate"],
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_537_904",
            systemMethods: [],
            imports: []
        )
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [productsDelegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let requestParam = KoParamSpec(
            label: "_",
            name: "request",
            typeText: "SKProductsRequest",
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoR43C_1",
            fileName: "KoR43C_1.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_43c_1",
            hostContainer: nil,
            visibility: nil,
            superclass: "NSObject",
            protocols: [],
            holderProtocolName: nil,
            methods: [
                KoRegroupMethodPlan(
                    method: KoRegroupExtractedMethod(
                        name: "ko_fetchProductPricesStart",
                        uniqueKey: "ko_fetchProductPricesStart",
                        file: "KoWebLogic.swift",
                        sourceText: "",
                        signatureText: "func ko_fetchProductPricesStart(_ request: SKProductsRequest)",
                        bodyText: body,
                        params: [requestParam],
                        returnTypeText: nil,
                        localNames: ["pending"],
                        isProtocolRequirement: false,
                        protocolName: nil,
                        needsKernelInstance: false,
                        hasObjcAttribute: false,
                        availabilityAttributes: [],
                        isOverride: false,
                        extendedType: nil,
                        inExtension: false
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
            methodName: "ko_fetchProductPricesStart",
            classPlan: classPlan,
            routing: [:],
            anchorMethods: [],
            regroupPlan: regroupPlan
        )
        let out = KoRegroupBodySyntaxPipeline.rewrite(body: body, context: context)
        XCTAssertTrue(out.contains("pending.delegate = KoKernel.ko_shared.ko_537_904"), out)
        XCTAssertFalse(out.contains("pending.delegate = self"), out)
    }

    func testSyncInSourceSkipsAdjustDelegateWhenHolderMissing() {
        let source = """
        func ko_setupAdjust(cfg: ADJConfig?) {
            cfg?.delegate = self
        }
        """
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 0,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let out = KoRegroupDelegateAccess.syncInSource(source, fileName: "Test.swift", plan: plan)
        XCTAssertEqual(out, source)
    }

    func testSyncInSourceRewritesLocalQueueAddSelf() {
        let source = """
        func ko_mergeTotal() {
            let queue = SKPaymentQueue.default()
            queue.add(self)
        }
        """
        let delegate = KoRegroupDelegateClassPlan(
            className: "KoR753_2",
            fileName: "KoR753_2.swift",
            protocols: ["SKPaymentTransactionObserver"],
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_753_2",
            systemMethods: [],
            imports: []
        )
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [delegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let out = KoRegroupDelegateAccess.syncInSource(source, fileName: "Test.swift", plan: plan)
        XCTAssertFalse(out.contains("queue.add(self)"), out)
        XCTAssertTrue(out.contains("queue.add(KoKernel.ko_shared.ko_753_2)"), out)
    }

    func testSyncInSourceRewritesSelfPaymentQueueCall() {
        let source = """
        func ko_mergeTotal() {
            self.paymentQueue(queue, updatedTransactions: queue.transactions)
        }
        """
        let delegate = KoRegroupDelegateClassPlan(
            className: "KoR753_2",
            fileName: "KoR753_2.swift",
            protocols: ["SKPaymentTransactionObserver"],
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_753_2",
            systemMethods: [],
            imports: []
        )
        let plan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [delegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let out = KoRegroupDelegateAccess.syncInSource(source, fileName: "Test.swift", plan: plan)
        XCTAssertTrue(out.contains("KoKernel.ko_shared.ko_753_2.paymentQueue("), out)
        XCTAssertFalse(out.contains("self.paymentQueue("), out)
    }

    func testBodyPipelineRewritesRequestDelegateWithManagerCarrier() {
        let source = """
        func ko_fetchProductPricesPrepare(_ ids: [String], completion: @escaping ([String: String]) -> Void) {
            var jobs: [() -> Void] = []
            jobs.append {
                KoKernel.ko_shared.ko_set("priceCompletion", completion as Any?)
            }
            jobs.append {
                let request = (KoRAC8_0.ko_current.ko_webBuildPriceRequest(flag: ids).manager)
                KoKernel.ko_shared.ko_set("priceRequest", request)
                request.delegate = self
                request.start()
            }
            for job in jobs { job() }
        }
        """
        let productsDelegate = KoRegroupDelegateClassPlan(
            className: "KoR59D_902",
            fileName: "KoR59D_902.swift",
            protocols: ["SKProductsRequestDelegate"],
            koSingletonName: "ko_shared902",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_59d_902",
            systemMethods: [],
            imports: []
        )
        let gestureDelegate = KoRegroupDelegateClassPlan(
            className: "KoR4D3_901",
            fileName: "KoR4D3_901.swift",
            protocols: ["UIGestureRecognizerDelegate"],
            koSingletonName: "ko_shared901",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_4d3_901",
            systemMethods: [],
            imports: []
        )
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [productsDelegate, gestureDelegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoR93E_7",
            fileName: "KoR93E_7.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_node",
            initParamName: "footer",
            koKernelHolderName: "ko_93e_7",
            hostContainer: nil,
            visibility: nil,
            superclass: "NSObject",
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_fetchProductPricesPrepare",
            classPlan: classPlan,
            routing: [:],
            anchorMethods: [],
            regroupPlan: regroupPlan
        )
        let out = KoRegroupBodySyntaxPipeline.rewrite(body: source, context: context)
        XCTAssertFalse(out.contains("ko_4d3_901"), out)
        XCTAssertTrue(out.contains("ko_59d_902"), out)
        XCTAssertFalse(out.contains("request.delegate = self"), out)
    }

    func testBodyPipelineRewritesReqDelegateWithManagerCarrier() {
        let source = """
        func ko_fetchProductPricesPrepare(_ ids: [String]) {
            let req = (KoRAC8_0.ko_current.ko_webBuildPriceRequest(flag: ids).manager)
            req.delegate = self
        }
        """
        let productsDelegate = KoRegroupDelegateClassPlan(
            className: "KoR59D_902",
            fileName: "KoR59D_902.swift",
            protocols: ["SKProductsRequestDelegate"],
            koSingletonName: "ko_shared902",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_59d_902",
            systemMethods: [],
            imports: []
        )
        let gestureDelegate = KoRegroupDelegateClassPlan(
            className: "KoR4D3_901",
            fileName: "KoR4D3_901.swift",
            protocols: ["UIGestureRecognizerDelegate"],
            koSingletonName: "ko_shared901",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_4d3_901",
            systemMethods: [],
            imports: []
        )
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [productsDelegate, gestureDelegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoR93E_7",
            fileName: "KoR93E_7.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_node",
            initParamName: "footer",
            koKernelHolderName: "ko_93e_7",
            hostContainer: nil,
            visibility: nil,
            superclass: "NSObject",
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_fetchProductPricesPrepare",
            classPlan: classPlan,
            routing: [:],
            anchorMethods: [],
            regroupPlan: regroupPlan
        )
        let out = KoRegroupBodySyntaxPipeline.rewrite(body: source, context: context)
        XCTAssertFalse(out.contains("ko_4d3_901"), out)
        XCTAssertTrue(out.contains("ko_59d_902"), out)
    }

    func testBodyPipelineRewritesGestureDelegateFromInteractivePopBinding() {
        let source = """
        func ko_makeNavigation(root: UIViewController) -> [String: Any] {
            let nav = UINavigationController(rootViewController: root)
            let gesture = nav.interactivePopGestureRecognizer
            gesture?.delegate = self
            return ["ko_v0": nav]
        }
        """
        let productsDelegate = KoRegroupDelegateClassPlan(
            className: "KoR59D_902",
            fileName: "KoR59D_902.swift",
            protocols: ["SKProductsRequestDelegate"],
            koSingletonName: "ko_shared902",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_59d_902",
            systemMethods: [],
            imports: []
        )
        let gestureDelegate = KoRegroupDelegateClassPlan(
            className: "KoR2EE_902",
            fileName: "KoR2EE_902.swift",
            protocols: ["UIGestureRecognizerDelegate"],
            koSingletonName: "ko_shared902",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_2ee_902",
            systemMethods: [],
            imports: []
        )
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [productsDelegate, gestureDelegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoR6C6_2",
            fileName: "KoR6C6_2.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_node",
            initParamName: "footer",
            koKernelHolderName: "ko_6c6_2",
            hostContainer: nil,
            visibility: nil,
            superclass: "NSObject",
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_makeNavigation",
            classPlan: classPlan,
            routing: [:],
            anchorMethods: [],
            regroupPlan: regroupPlan
        )
        let out = KoRegroupBodySyntaxPipeline.rewrite(body: source, context: context)
        XCTAssertTrue(out.contains("ko_2ee_902"), out)
        XCTAssertFalse(out.contains("ko_59d_902"), out)
    }

    func testBodyPipelineRewritesKoIapStartObserverCalls() {
        let source = """
        func ko_iapStart() {
            let queue = SKPaymentQueue.default()
            var jobs: [() -> Void] = []
            jobs.append { queue.add(self) }
            jobs.append { self.paymentQueue(queue, updatedTransactions: queue.transactions) }
            for job in jobs { job() }
        }
        """
        let delegate = KoRegroupDelegateClassPlan(
            className: "KoR993_902",
            fileName: "KoRA52_9.swift",
            protocols: ["SKPaymentTransactionObserver"],
            koSingletonName: "ko_shared902",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_993_902",
            systemMethods: [],
            imports: []
        )
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_iapQueueUpdatedTransactions": KoRegroupMethodRoute(
                methodName: "ko_iapQueueUpdatedTransactions",
                className: "KoR187_22",
                accessPath: "KoKernel.ko_shared.ko_187_22",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
        ]
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 2,
            classCount: 1,
            classes: [],
            methodRouting: routing,
            objcMethodRouting: [:],
            delegateClasses: [delegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoR1AC_3",
            fileName: "KoR187_22.swift",
            typeKind: .class,
            form: .singleton,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_1ac_3",
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_iapStart",
            classPlan: classPlan,
            routing: routing,
            anchorMethods: [],
            regroupPlan: regroupPlan
        )
        let out = KoRegroupBodySyntaxPipeline.rewrite(body: source, context: context)
        XCTAssertFalse(out.contains("queue.add(self)"), out)
        XCTAssertTrue(out.contains("queue.add(KoKernel.ko_shared.ko_993_902)"), out)
        XCTAssertTrue(out.contains("KoKernel.ko_shared.ko_187_22.ko_iapQueueUpdatedTransactions("), out)
        XCTAssertFalse(out.contains("self.paymentQueue("), out)
    }

    func testBodyPipelineRewritesPaymentQueueWithServiceLabeledParams() {
        let source = """
        func ko_iapStart() {
            let queue = SKPaymentQueue.default()
            var jobs: [() -> Void] = []
            jobs.append { self.paymentQueue(queue, updatedTransactions: queue.transactions) }
            for job in jobs { job() }
        }
        """
        let delegate = KoRegroupDelegateClassPlan(
            className: "KoR993_902",
            fileName: "KoRA52_9.swift",
            protocols: ["SKPaymentTransactionObserver"],
            koSingletonName: "ko_shared902",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_993_902",
            systemMethods: [],
            imports: []
        )
        let service = KoParamSpec(
            label: "service",
            name: "queue",
            typeText: "SKPaymentQueue",
            defaultValue: nil,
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
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_iapQueueUpdatedTransactions": KoRegroupMethodRoute(
                methodName: "ko_iapQueueUpdatedTransactions",
                className: "KoR349_0",
                accessPath: "KoR349_0.ko_live",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: [service, log]
            ),
        ]
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 2,
            classCount: 1,
            classes: [],
            methodRouting: routing,
            objcMethodRouting: [:],
            delegateClasses: [delegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoR1AC_3",
            fileName: "KoR1AC_3.swift",
            typeKind: .class,
            form: .singleton,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_1ac_3",
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_iapStart",
            classPlan: classPlan,
            routing: routing,
            anchorMethods: [],
            regroupPlan: regroupPlan
        )
        let out = KoRegroupBodySyntaxPipeline.rewrite(body: source, context: context)
        XCTAssertTrue(
            out.contains("KoR349_0.ko_live.ko_iapQueueUpdatedTransactions(service: queue, log: queue.transactions)"),
            out
        )
        XCTAssertFalse(out.contains("ko_iapQueueUpdatedTransactions(queue.transactions)"), out)
    }

    func testBodyPipelineRewritesPaymentQueueWithSingleUnlabeledTransactionsParam() {
        let source = """
        func ko_iapStart() {
            let queue = SKPaymentQueue.default()
            self.paymentQueue(queue, updatedTransactions: queue.transactions)
        }
        """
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
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_iapQueueUpdatedTransactions": KoRegroupMethodRoute(
                methodName: "ko_iapQueueUpdatedTransactions",
                className: "KoR187_22",
                accessPath: "KoKernel.ko_shared.ko_187_22",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: [transactions]
            ),
        ]
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 2,
            classCount: 1,
            classes: [],
            methodRouting: routing,
            objcMethodRouting: [:],
            delegateClasses: [],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoRAAA_1",
            fileName: "KoRAAA_1.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_aaa_1",
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_iapStart",
            classPlan: classPlan,
            routing: routing,
            anchorMethods: [],
            regroupPlan: regroupPlan
        )
        let out = KoRegroupBodySyntaxPipeline.rewrite(body: source, context: context)
        XCTAssertTrue(out.contains("KoKernel.ko_shared.ko_187_22.ko_iapQueueUpdatedTransactions(queue.transactions)"), out)
        XCTAssertFalse(out.contains("service:"), out)
    }

    func testBodyPipelineUsesCallSiteCatalogWhenRoutingParamsEmpty() {
        let source = """
        func ko_iapStart() {
            let queue = SKPaymentQueue.default()
            self.paymentQueue(queue, updatedTransactions: queue.transactions)
        }
        """
        let service = KoParamSpec(
            label: "service",
            name: "queue",
            typeText: "SKPaymentQueue",
            defaultValue: nil,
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
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_iapQueueUpdatedTransactions": KoRegroupMethodRoute(
                methodName: "ko_iapQueueUpdatedTransactions",
                className: "KoR187_22",
                accessPath: "KoKernel.ko_shared.ko_187_22",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            ),
        ]
        let catalog = KoCallSitePlanCatalog(byName: [
            "ko_iapQueueUpdatedTransactions": [
                KoParamTransformPlan(
                    methodName: "ko_iapQueueUpdatedTransactions",
                    originalParams: [log],
                    params: [service, log],
                    mode: .syncSignature,
                    isStatic: false,
                    isPriorityBatch: false,
                    unwrapStatements: [],
                    wrappedSourceParams: []
                ),
            ],
        ])
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 2,
            classCount: 1,
            classes: [],
            methodRouting: routing,
            objcMethodRouting: [:],
            delegateClasses: [],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoR1AC_3",
            fileName: "KoR187_22.swift",
            typeKind: .class,
            form: .singleton,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_1ac_3",
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_iapStart",
            classPlan: classPlan,
            routing: routing,
            anchorMethods: [],
            regroupPlan: regroupPlan,
            callSiteCatalog: catalog
        )
        let out = KoRegroupBodySyntaxPipeline.rewrite(body: source, context: context)
        XCTAssertTrue(
            out.contains("KoKernel.ko_shared.ko_187_22.ko_iapQueueUpdatedTransactions(service: queue, log: queue.transactions)"),
            out
        )
        XCTAssertFalse(out.contains("ko_iapQueueUpdatedTransactions(queue.transactions)"), out)
    }

    func testDelegateCallBuilderIncludesServiceLabelForPaymentQueue() {
        let service = KoParamSpec(
            label: "service",
            name: "queue",
            typeText: "SKPaymentQueue",
            defaultValue: nil,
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
        let route = KoRegroupMethodRoute(
            methodName: "ko_iapQueueUpdatedTransactions",
            className: "KoR349_0",
            accessPath: "KoR349_0.ko_live",
            form: .singleton,
            wrapStyle: .direct,
            syntheticParams: [],
            originalParams: [service, log]
        )
        let delegate = KoRegroupDelegateMethodPlan(
            protocolName: "SKPaymentTransactionObserver",
            methodName: "paymentQueue",
            signatureText: "paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction])",
            sourceText: "",
            logicMethod: "ko_iapQueueUpdatedTransactions",
            comment: nil
        )
        let suffix = KoRegroupDelegateCallBuilder.callSuffix(
            for: delegate,
            logicMethod: "ko_iapQueueUpdatedTransactions",
            route: route
        )
        XCTAssertEqual(suffix, "(service: queue, log: transactions)")
    }

    func testDelegateCallBuilderUsesDefaultForSyntheticDoubleOnAdjustAttribution() {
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
            typeText: "UInt",
            defaultValue: "6",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let window = KoParamSpec(
            label: "window",
            name: "weight",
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
        let delegate = KoRegroupDelegateMethodPlan(
            protocolName: "AdjustDelegate",
            methodName: "adjustAttributionChanged",
            signatureText: "adjustAttributionChanged(_ attribution: ADJAttribution?)",
            sourceText: "",
            logicMethod: "ko_handleAdjustAttribution",
            comment: nil
        )
        let suffix = KoRegroupDelegateCallBuilder.callSuffix(for: delegate, plan: plan)
        XCTAssertEqual(suffix, "(theme: attribution, constraint: 6, window: 0.5)")
    }

    func testBodyPipelineDoesNotRewriteUnrelatedAddSelf() {
        let source = """
        func ko_mergeTotal() {
            items.add(self)
        }
        """
        let delegate = KoRegroupDelegateClassPlan(
            className: "KoR993_902",
            fileName: "KoRA52_9.swift",
            protocols: ["SKPaymentTransactionObserver"],
            koSingletonName: "ko_shared902",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_993_902",
            systemMethods: [],
            imports: []
        )
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 1,
            classCount: 1,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [delegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoRAAA_1",
            fileName: "KoRAAA_1.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_aaa_1",
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let context = KoRegroupBodyCallContext(
            methodName: "ko_mergeTotal",
            classPlan: classPlan,
            routing: [:],
            anchorMethods: [],
            regroupPlan: regroupPlan
        )
        let out = KoRegroupBodySyntaxPipeline.rewrite(body: source, context: context)
        XCTAssertTrue(out.contains("items.add(self)"), out)
    }

    func testBodyPipelineThenRoutingArgumentSyncPreservesAugmentedPaymentQueueCall() {
        let client = KoParamSpec(
            label: "client",
            name: "delta",
            typeText: "UInt",
            defaultValue: "5",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let rate = KoParamSpec(
            label: "rate",
            name: "error",
            typeText: "CGFloat",
            defaultValue: "0.465",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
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
        let signal = KoParamSpec(
            label: "signal",
            name: "source",
            typeText: "Double",
            defaultValue: "0.704",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
        let augmentPlan = KoParamTransformPlan(
            methodName: "ko_iapQueueUpdatedTransactions",
            originalParams: [transactions],
            params: [client, rate, transactions, signal],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_iapQueueUpdatedTransactions": [augmentPlan]])
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_iapQueueUpdatedTransactions": KoRegroupMethodRoute(
                methodName: "ko_iapQueueUpdatedTransactions",
                className: "KoR0DC_4",
                accessPath: "KoKernel.ko_shared.ko_0dc_4.ko_e30_1",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: [transactions]
            ),
        ]
        let delegate = KoRegroupDelegateClassPlan(
            className: "KoR59D_904",
            fileName: "KoR59D_904.swift",
            protocols: ["SKPaymentTransactionObserver"],
            koSingletonName: "ko_shared904",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_59d_904",
            systemMethods: [],
            imports: []
        )
        let regroupPlan = KoRegroupPlan(
            seedLabel: "test",
            seedValue: 0,
            layer: 2,
            classCount: 1,
            classes: [],
            methodRouting: routing,
            objcMethodRouting: [:],
            delegateClasses: [delegate],
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let classPlan = KoRegroupClassPlan(
            index: 0,
            className: "KoR790_0",
            fileName: "KoR790_0.swift",
            typeKind: .class,
            form: .singleton,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_host",
            initParamName: "kernel",
            koKernelHolderName: "ko_790_0",
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let source = """
        func ko_iapStart() {
            let queue = SKPaymentQueue.default()
            var jobs: [() -> Void] = []
            jobs.append { self.paymentQueue(queue, updatedTransactions: queue.transactions) }
            for job in jobs { job() }
        }
        """
        let context = KoRegroupBodyCallContext(
            methodName: "ko_iapStart",
            classPlan: classPlan,
            routing: routing,
            anchorMethods: [],
            regroupPlan: regroupPlan,
            callSiteCatalog: catalog
        )
        let body = KoRegroupBodySyntaxPipeline.rewrite(body: source, context: context)
        let wrapped = """
        final class KoR790_0 {
        \(body)
        }
        """
        let synced = KoRegroupRoutingCallArgumentSync.sync(
            source: wrapped,
            fileName: "KoR790_0.swift",
            catalog: catalog
        )
        XCTAssertFalse(synced.contains("signal: queue.transactions"), synced)
        XCTAssertTrue(synced.contains("signal: 0.704"), synced)
        XCTAssertTrue(synced.contains("queue.transactions"), synced)
        XCTAssertFalse(
            synced.contains("ko_iapQueueUpdatedTransactions(client: 5 , rate: 0.465, [], signal: 0.704 rate:"),
            synced
        )
    }

    func testPaymentQueueDelegateDoesNotBindQueueToSyntheticDoubleTarget() {
        let target = KoParamSpec(
            label: "target",
            name: "service",
            typeText: "Double",
            defaultValue: "0.431",
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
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
        let plan = KoParamTransformPlan(
            methodName: "ko_iapQueueUpdatedTransactions",
            originalParams: [transactions],
            params: [target, transactions],
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        let catalog = KoCallSitePlanCatalog(byName: ["ko_iapQueueUpdatedTransactions": [plan]])
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_iapQueueUpdatedTransactions": KoRegroupMethodRoute(
                methodName: "ko_iapQueueUpdatedTransactions",
                className: "KoRB3D_6",
                accessPath: "KoKernel.ko_shared.ko_b3d_6",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: [transactions]
            ),
        ]
        let source = """
        func ko_iapStart() {
            paymentQueue(SKPaymentQueue.default(), updatedTransactions: SKPaymentQueue.default().transactions)
        }
        """
        let context = KoRegroupBodyCallContext(
            methodName: "ko_iapStart",
            classPlan: KoRegroupClassPlan(
                index: 0,
                className: "KoRBF5_1",
                fileName: "KoRBF5_1.swift",
                typeKind: .class,
                form: .singleton,
                koSingletonName: "ko_shared",
                koKernelPropertyName: "ko_host",
                initParamName: "kernel",
                koKernelHolderName: "ko_bf5_1",
                hostContainer: nil,
                visibility: nil,
                superclass: nil,
                protocols: [],
                holderProtocolName: nil,
                methods: [],
                imports: []
            ),
            routing: routing,
            anchorMethods: [],
            regroupPlan: KoRegroupPlan(
                seedLabel: "test",
                seedValue: 0,
                layer: 1,
                classCount: 1,
                classes: [],
                methodRouting: routing,
                objcMethodRouting: [:],
                delegateClasses: [],
                anchorMethods: [],
                containerPatches: [],
                hostFacadePatches: []
            ),
            callSiteCatalog: catalog
        )
        let out = KoRegroupBodySyntaxPipeline.rewrite(body: source, context: context)
        XCTAssertTrue(out.contains("target: 0.431") || out.contains("target:0.431"), out)
        XCTAssertFalse(out.contains("target: queue"), out)
        XCTAssertFalse(out.contains("target: SKPaymentQueue.default()"), out)
        XCTAssertTrue(out.contains("queue.transactions") || out.contains("transactions"), out)
    }

    func testDelegateCallBuilderRejectsHomonymQueueForIntScoreParam() {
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
            name: "queue",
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
        )
        let delegate = KoRegroupDelegateMethodPlan(
            protocolName: "SKPaymentTransactionObserver",
            methodName: "paymentQueue",
            signatureText: "paymentQueue(_ queue: SKPaymentQueue, updatedTransactions transactions: [SKPaymentTransaction])",
            sourceText: "",
            logicMethod: "ko_iapQueueUpdatedTransactions",
            comment: nil
        )
        let suffix = KoRegroupDelegateCallBuilder.callSuffix(for: delegate, plan: plan)
        XCTAssertFalse(suffix.contains("score: queue"), suffix)
        XCTAssertTrue(suffix.contains("score: 3"), suffix)
    }
}
