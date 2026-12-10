import XCTest
@testable import KoAst

final class RegroupProtocolHolderTests: XCTestCase {
    func testPickCountRespectsMinOneAndPercentRange() {
        var rng = KoSeededRNG(seed: 42)
        var classes = (0..<10).map { makeInstanceClass(index: $0, name: "KoRTEST_\($0)") }
        KoRegroupProtocolHolder.apply(to: &classes, layer: 1, rng: &rng)
        let picked = classes.filter { $0.holderProtocolName != nil }
        XCTAssertGreaterThanOrEqual(picked.count, 1)
        XCTAssertLessThanOrEqual(picked.count, 6)
    }

    func testKernelPatchUsesProtocolType() {
        let cls = makeInstanceClass(index: 0, name: "KoRABC_1")
        var classes = [cls]
        var rng = KoSeededRNG(seed: 1)
        KoRegroupProtocolHolder.apply(to: &classes, layer: 1, rng: &rng)
        guard let updated = classes.first, let proto = updated.holderProtocolName else {
            XCTFail("expected protocol holder")
            return
        }
        XCTAssertEqual(proto, "KoRABC_1Protocol")
        XCTAssertTrue(updated.protocols.contains(proto))

        let assignment = KoRegroupHolderAssignment(
            holder: "ko_holder",
            className: updated.className,
            propertyType: updated.holderProtocolName,
            initParam: updated.initParamName,
            kernelRef: .initReceiver
        )
        XCTAssertEqual(assignment.propertyType, proto)
        XCTAssertEqual(assignment.className, "KoRABC_1")
    }

    func testProtocolLinesIncludePublishedMethods() {
        let method = KoRegroupExtractedMethod(
            name: "ko_ping",
            uniqueKey: "ko_ping",
            file: "KoKernel.swift",
            sourceText: "",
            signatureText: "func ko_ping()",
            bodyText: "{}",
            params: [],
            returnTypeText: nil,
            localNames: [],
            isProtocolRequirement: false,
            protocolName: nil,
            needsKernelInstance: true,
            hasObjcAttribute: false,
            availabilityAttributes: [],
            isOverride: false,
            extendedType: nil,
            inExtension: false
        )
        let plan = makeInstanceClass(index: 0, name: "KoRABC_2").with(
            holderProtocolName: "KoRABC_2Protocol",
            methods: [
                KoRegroupMethodPlan(
                    method: method,
                    classIndex: 0,
                    wrapStyle: .direct,
                    syntheticParams: [],
                    comment: nil
                ),
            ]
        )
        let lines = KoRegroupProtocolHolder.protocolLines(for: plan, allClasses: [plan]) ?? []
        XCTAssertTrue(lines.contains("protocol KoRABC_2Protocol {"))
        XCTAssertTrue(lines.contains { $0.contains("func ko_ping()") })
    }

    func testObjcBridgeClassSkipsProtocolHolder() {
        let objcMethod = KoRegroupExtractedMethod(
            name: "ko_objc_webOnNotification",
            uniqueKey: "ko_objc_webOnNotification",
            file: "KoRFBA_3.swift",
            sourceText: "",
            signatureText: "@objc func ko_objc_webOnNotification(_ note: Notification)",
            bodyText: "{}",
            params: [],
            returnTypeText: nil,
            localNames: [],
            isProtocolRequirement: false,
            protocolName: nil,
            needsKernelInstance: true,
            hasObjcAttribute: true,
            availabilityAttributes: [],
            isOverride: false,
            extendedType: "KoRFBA_3",
            inExtension: false
        )
        let plan = KoRegroupMethodPlan(
            method: objcMethod,
            classIndex: 0,
            wrapStyle: .direct,
            syntheticParams: [],
            comment: nil
        )
        var classes = [
            makeInstanceClass(index: 0, name: "KoRFBA_3").with(
                holderProtocolName: nil,
                methods: [plan]
            ),
            makeInstanceClass(index: 1, name: "KoRSAFE_1"),
        ]
        var rng = KoSeededRNG(seed: 1)
        KoRegroupProtocolHolder.apply(to: &classes, layer: 1, rng: &rng)
        XCTAssertNil(classes[0].holderProtocolName)
        XCTAssertNotNil(classes[1].holderProtocolName)
    }

    func testStructInstanceCanUseProtocolHolder() {
        var classes = [makeInstanceClass(index: 0, name: "KoRSTRUCT_1", typeKind: KoRegroupTypeKind.struct)]
        var rng = KoSeededRNG(seed: 1)
        KoRegroupProtocolHolder.apply(to: &classes, layer: 1, rng: &rng)
        XCTAssertEqual(classes[0].holderProtocolName, "KoRSTRUCT_1Protocol")
        XCTAssertTrue(classes[0].protocols.contains("KoRSTRUCT_1Protocol"))
    }

    func testProtocolIncludesNestedHolders() {
        let l1 = makeInstanceClass(index: 0, name: "KoRHOST_1").with(
            holderProtocolName: "KoRHOST_1Protocol",
            methods: []
        )
        let nested = KoRegroupClassPlan(
            index: 1,
            className: "KoRNest_1",
            fileName: "KoRHOST_1.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_kernel",
            initParamName: "value",
            koKernelHolderName: "ko_nested",
            hostContainer: KoRegroupHostContext(
                className: "KoRHOST_1",
                fileName: "KoRHOST_1.swift",
                form: .instance,
                singletonName: nil,
                kernelHolderName: nil,
                kernelPropertyName: "ko_kernel",
                kernelInitParamName: "value"
            ),
            visibility: .internal,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
        let lines = KoRegroupProtocolHolder.protocolLines(for: l1, allClasses: [l1, nested]) ?? []
        XCTAssertTrue(lines.contains("    var ko_nested: KoRNest_1! { get }"))
    }

    func testProtocolRequirementStripsDefaultArguments() {
        let method = KoRegroupExtractedMethod(
            name: "ko_manualLogin",
            uniqueKey: "ko_manualLogin",
            file: "T.swift",
            sourceText: "",
            signatureText: "",
            bodyText: "{}",
            params: [
                KoParamSpec(
                    label: "needsRegister",
                    name: "needsRegister",
                    typeText: "Bool",
                    defaultValue: "true",
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "completion",
                    name: "completion",
                    typeText: "@escaping ([String: Any]) -> Void",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: true,
                    isInout: false,
                    useStatements: []
                ),
            ],
            returnTypeText: nil,
            localNames: [],
            isProtocolRequirement: false,
            protocolName: nil,
            needsKernelInstance: true,
            hasObjcAttribute: false,
            availabilityAttributes: [],
            isOverride: false,
            extendedType: nil,
            inExtension: false
        )
        let plan = KoRegroupMethodPlan(
            method: method,
            classIndex: 0,
            wrapStyle: .direct,
            syntheticParams: [],
            comment: nil
        )
        let sig = KoRegroupProtocolHolder.protocolRequirement(for: plan)
        XCTAssertFalse(sig.contains("= true"))
    }

    func testLayer2Skipped() {
        var classes = [makeInstanceClass(index: 0, name: "KoRABC_3", hostContainer: true)]
        var rng = KoSeededRNG(seed: 99)
        KoRegroupProtocolHolder.apply(to: &classes, layer: 2, rng: &rng)
        XCTAssertNil(classes[0].holderProtocolName)
    }

    func testEmptyProtocolLinesSkipped() {
        let plan = makeInstanceClass(index: 0, name: "KoRABC_4").with(
            holderProtocolName: "KoRABC_4Protocol",
            methods: []
        )
        XCTAssertNil(KoRegroupProtocolHolder.protocolLines(for: plan))
    }

    func testProtocolLinesIncludeNestedHolderProperties() {
        let plan = makeInstanceClass(index: 0, name: "KoR206_9").with(
            holderProtocolName: "KoR206_9Protocol",
            methods: []
        )
        let containerPatch = KoRegroupContainerPatch(
            containerClassName: "KoR206_9",
            fileName: "KoR206_9.swift",
            holderAssignments: [
                KoRegroupHolderAssignment(
                    holder: "ko_872_1",
                    className: "KoR872_1",
                    initParam: "callback",
                    kernelRef: .initReceiver
                ),
                KoRegroupHolderAssignment(
                    holder: "ko_2d6_2",
                    className: "KoR2D6_2",
                    initParam: "table",
                    kernelRef: .initReceiver
                ),
            ]
        )
        let lines = KoRegroupProtocolHolder.protocolLines(
            for: plan,
            containerPatch: containerPatch
        ) ?? []
        XCTAssertTrue(lines.contains("protocol KoR206_9Protocol {"))
        XCTAssertTrue(lines.contains { $0.contains("var ko_872_1: KoR872_1!") })
        XCTAssertTrue(lines.contains { $0.contains("var ko_2d6_2: KoR2D6_2!") })
    }

    func testProtocolLinesDeduplicateFacadeMethods() {
        let method = KoRegroupExtractedMethod(
            name: "ko_getConfig",
            uniqueKey: "ko_getConfig",
            file: "T.swift",
            sourceText: "",
            signatureText: "func ko_getConfig(completion: @escaping (Bool) -> Void)",
            bodyText: "{}",
            params: [],
            returnTypeText: nil,
            localNames: [],
            isProtocolRequirement: false,
            protocolName: nil,
            needsKernelInstance: true,
            hasObjcAttribute: false,
            availabilityAttributes: [],
            isOverride: false,
            extendedType: nil,
            inExtension: false
        )
        let plan = makeInstanceClass(index: 0, name: "KoRDUP_1").with(
            holderProtocolName: "KoRDUP_1Protocol",
            methods: [
                KoRegroupMethodPlan(
                    method: method,
                    classIndex: 0,
                    wrapStyle: .direct,
                    syntheticParams: [],
                    comment: nil
                ),
            ]
        )
        let facadePatch = KoRegroupHostFacadePatch(
            hostClassName: "KoRDUP_1",
            fileName: "KoRDUP_1.swift",
            methods: [
                KoRegroupHostFacadeMethod(
                    signature: "ko_getConfig(completion: @escaping (Bool) -> Void)",
                    holderName: "ko_nested",
                    callArgs: "completion: completion",
                    returnPrefix: "",
                    isStatic: false,
                    availabilityAttributes: []
                ),
            ]
        )
        let lines = KoRegroupProtocolHolder.protocolLines(
            for: plan,
            hostFacadePatch: facadePatch
        ) ?? []
        let methodLines = lines.filter { $0.contains("ko_getConfig") }
        XCTAssertEqual(methodLines.count, 1, lines.joined(separator: "\n"))
    }

    func testProtocolHolderCallSyncInsertsDefaultArgs() {
        let method = KoRegroupExtractedMethod(
            name: "ko_manualLogin",
            uniqueKey: "ko_manualLogin",
            file: "T.swift",
            sourceText: "",
            signatureText: "",
            bodyText: "{}",
            params: [
                KoParamSpec(
                    label: "needsRegister",
                    name: "needsRegister",
                    typeText: "Bool",
                    defaultValue: "true",
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "completion",
                    name: "completion",
                    typeText: "@escaping ([String: Any]) -> Void",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: true,
                    isInout: false,
                    useStatements: []
                ),
            ],
            returnTypeText: nil,
            localNames: [],
            isProtocolRequirement: false,
            protocolName: nil,
            needsKernelInstance: true,
            hasObjcAttribute: false,
            availabilityAttributes: [],
            isOverride: false,
            extendedType: nil,
            inExtension: false
        )
        let plan = makeInstanceClass(index: 0, name: "KoRTEST_9").with(
            holderProtocolName: "KoRTEST_9Protocol",
            methods: [
                KoRegroupMethodPlan(
                    method: method,
                    classIndex: 0,
                    wrapStyle: .direct,
                    syntheticParams: [],
                    comment: nil
                ),
            ]
        )
        let source = """
        final class KoRNest {
            func ko_ping() {
                KoKernel.ko_shared.ko_holder_0.ko_manualLogin { _ in }
            }
        }
        """
        let synced = KoRegroupProtocolHolderCallSync.sync(
            source: source,
            fileName: "T.swift",
            protocolHolderClasses: [plan]
        )
        XCTAssertTrue(synced.contains("needsRegister: true"), synced)
    }

    func testProtocolHolderCallSyncInsertsDefaultArgsInDeclarationOrder() {
        let method = KoRegroupExtractedMethod(
            name: "ko_getStrategy",
            uniqueKey: "ko_getStrategy",
            file: "T.swift",
            sourceText: "",
            signatureText: "",
            bodyText: "{}",
            params: [
                KoParamSpec(
                    label: "registry",
                    name: "segment",
                    typeText: "Double",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "transition",
                    name: "preference",
                    typeText: "CGFloat",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "needsRegister",
                    name: "needsRegister",
                    typeText: "Bool",
                    defaultValue: "true",
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                ),
                KoParamSpec(
                    label: "completion",
                    name: "completion",
                    typeText: "@escaping ([String: Any]) -> Void",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: true,
                    isInout: false,
                    useStatements: []
                ),
            ],
            returnTypeText: nil,
            localNames: [],
            isProtocolRequirement: false,
            protocolName: nil,
            needsKernelInstance: true,
            hasObjcAttribute: false,
            availabilityAttributes: [],
            isOverride: false,
            extendedType: nil,
            inExtension: false
        )
        let plan = makeInstanceClass(index: 0, name: "KoR64E_18").with(
            holderProtocolName: "KoR64E_18Protocol",
            methods: [
                KoRegroupMethodPlan(
                    method: method,
                    classIndex: 0,
                    wrapStyle: .direct,
                    syntheticParams: [],
                    comment: nil
                ),
            ]
        )
        let source = """
        enum KoRB72_0 {
            static func ko_autoLogin(completion: @escaping ([String: Any]) -> Void) {
                KoKernel.ko_shared.ko_holder_0.ko_getStrategy(registry: 0.844, transition: 4.80, completion: completion)
            }
        }
        """
        let synced = KoRegroupProtocolHolderCallSync.sync(
            source: source,
            fileName: "T.swift",
            protocolHolderClasses: [plan]
        )
        let normalized = synced.replacingOccurrences(of: " ", with: "")
        XCTAssertTrue(
            normalized.contains("ko_getStrategy(registry:0.844,transition:4.80,needsRegister:true,completion:completion)"),
            synced
        )
        XCTAssertFalse(
            normalized.contains("ko_getStrategy(needsRegister:true,registry:"),
            synced
        )
    }

    func testSyncProtocolBlockReplacesEmptyStub() {
        let plan = makeInstanceClass(index: 0, name: "KoR206_9").with(
            holderProtocolName: "KoR206_9Protocol",
            methods: []
        )
        let containerPatch = KoRegroupContainerPatch(
            containerClassName: "KoR206_9",
            fileName: "KoR206_9.swift",
            holderAssignments: [
                KoRegroupHolderAssignment(
                    holder: "ko_872_1",
                    className: "KoR872_1",
                    initParam: "callback",
                    kernelRef: .initReceiver
                ),
            ]
        )
        let source = """
        protocol KoR206_9Protocol {
        }

        final class KoR206_9: KoR206_9Protocol {
            var ko_872_1: KoR872_1!
        }
        """
        let synced = KoRegroupProtocolHolder.syncProtocolBlock(
            source: source,
            plan: plan,
            hostFacadePatch: nil,
            containerPatch: containerPatch
        )
        XCTAssertTrue(synced.contains("var ko_872_1: KoR872_1!"), synced)
    }

    func testSyncHolderChainCallsSkipsProtocolTypedKernelHolder() {
        let patches = [
            KoRegroupHostFacadePatch(
                hostClassName: "KoREBA_13",
                fileName: "KoREBA_13.swift",
                methods: [
                    KoRegroupHostFacadeMethod(
                        signature: "ko_2e9_1_2()",
                        holderName: "ko_nested",
                        callArgs: "",
                        returnPrefix: "",
                        isStatic: false,
                        availabilityAttributes: []
                    ),
                ]
            ),
        ]
        let containerPatches = [
            KoRegroupContainerPatch(
                containerClassName: "KoKernel",
                fileName: "KoKernel.swift",
                holderAssignments: [
                    KoRegroupHolderAssignment(
                        holder: "ko_eba_13",
                        className: "KoREBA_13",
                        propertyType: "KoREBA_13Protocol",
                        initParam: "frame",
                        kernelRef: .initReceiver
                    ),
                ]
            ),
        ]
        let source = """
        func ko_call() {
            KoKernel.ko_shared.ko_eba_13.ko_nested.ko_2e9_1_2()
        }
        """
        let synced = KoRegroupProtocolHolder.syncHolderChainCalls(
            source: source,
            hostFacadePatches: patches,
            kernelHolderByClass: ["KoREBA_13": "ko_eba_13"],
            protocolTypedKernelHolders: KoRegroupProtocolHolder.protocolTypedKernelHolders(from: containerPatches)
        )
        XCTAssertTrue(synced.contains("ko_eba_13.ko_nested.ko_2e9_1_2"), synced)
    }

    func testSyncHolderChainCallsShortensConcreteKernelHolder() {
        let patches = [
            KoRegroupHostFacadePatch(
                hostClassName: "KoREB0_8",
                fileName: "KoREB0_8.swift",
                methods: [
                    KoRegroupHostFacadeMethod(
                        signature: "ko_ping()",
                        holderName: "ko_nested",
                        callArgs: "",
                        returnPrefix: "",
                        isStatic: false,
                        availabilityAttributes: []
                    ),
                ]
            ),
        ]
        let source = """
        func ko_call() {
            KoKernel.ko_shared.ko_eb0_8.ko_nested.ko_ping()
        }
        """
        let synced = KoRegroupProtocolHolder.syncHolderChainCalls(
            source: source,
            hostFacadePatches: patches,
            kernelHolderByClass: ["KoREB0_8": "ko_eb0_8"],
            hostSourcesByClassName: [
                "KoREB0_8": """
                final class KoREB0_8 {
                    func ko_ping() {
                        ko_nested.ko_ping()
                    }
                }
                """,
            ]
        )
        XCTAssertTrue(synced.contains("KoKernel.ko_shared.ko_eb0_8.ko_ping()"), synced)
        XCTAssertFalse(synced.contains("ko_nested.ko_ping"), synced)
    }

    func testSyncHolderChainCallsSkipsShortenWithoutFacadeForwarder() {
        let patches = [
            KoRegroupHostFacadePatch(
                hostClassName: "KoREB0_8",
                fileName: "KoREB0_8.swift",
                methods: [
                    KoRegroupHostFacadeMethod(
                        signature: "ko_mergeDetail(_ cookie: Int)",
                        holderName: "ko_nested",
                        callArgs: "cookie",
                        returnPrefix: "",
                        isStatic: false,
                        availabilityAttributes: []
                    ),
                ]
            ),
        ]
        let source = """
        func ko_call() {
            KoKernel.ko_shared.ko_eb0_8.ko_nested.ko_mergeDetail(4)
        }
        """
        let synced = KoRegroupProtocolHolder.syncHolderChainCalls(
            source: source,
            hostFacadePatches: patches,
            kernelHolderByClass: ["KoREB0_8": "ko_eb0_8"],
            hostSourcesByClassName: [
                "KoREB0_8": """
                final class KoREB0_8 {
                    var ko_nested: KoRNest_1!
                }
                """,
            ]
        )
        XCTAssertTrue(synced.contains("ko_eb0_8.ko_nested.ko_mergeDetail"), synced)
        XCTAssertFalse(synced.contains("ko_eb0_8.ko_mergeDetail"), synced)
    }

    private func makeInstanceClass(
        index: Int,
        name: String,
        hostContainer: Bool = false,
        typeKind: KoRegroupTypeKind = .class
    ) -> KoRegroupClassPlan {
        KoRegroupClassPlan(
            index: index,
            className: name,
            fileName: "\(name).swift",
            typeKind: typeKind,
            form: .instance,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_kernel",
            initParamName: "value",
            koKernelHolderName: "ko_holder_\(index)",
            hostContainer: hostContainer
                ? KoRegroupHostContext(
                    className: "KoRHOST_1",
                    fileName: "KoRHOST_1.swift",
                    form: .instance,
                    singletonName: nil,
                    kernelHolderName: "ko_host_holder",
                    kernelPropertyName: "ko_kernel",
                    kernelInitParamName: "value"
                )
                : nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
    }
}

private extension KoRegroupClassPlan {
    func with(holderProtocolName: String?, methods: [KoRegroupMethodPlan]) -> KoRegroupClassPlan {
        var protocols = self.protocols
        if let holderProtocolName, !protocols.contains(holderProtocolName) {
            protocols.append(holderProtocolName)
        }
        return KoRegroupClassPlan(
            index: index,
            className: className,
            fileName: fileName,
            typeKind: typeKind,
            form: form,
            koSingletonName: koSingletonName,
            koKernelPropertyName: koKernelPropertyName,
            initParamName: initParamName,
            koKernelHolderName: koKernelHolderName,
            hostContainer: hostContainer,
            visibility: visibility,
            superclass: superclass,
            protocols: protocols,
            holderProtocolName: holderProtocolName,
            methods: methods,
            imports: imports
        )
    }
}
