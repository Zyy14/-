import XCTest
@testable import KoAst

final class RegroupProtocolHolderRoutingTests: XCTestCase {
    func testKernelMapsLinkProtocolTypedHolderToConcreteClass() throws {
        let kernel = """
        @objcMembers class KoKernel: NSObject {
            static let ko_shared = KoKernel()
            var ko_ce6_7: KoRCE6_7Protocol!
            override init() {
                super.init()
                ko_ce6_7 = KoRCE6_7(vertex: self)
            }
        }
        """
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        try kernel.write(to: dir.appendingPathComponent("KoKernel.swift"), atomically: true, encoding: .utf8)
        try """
        protocol KoRCE6_7Protocol {}
        final class KoRCE6_7: NSObject, KoRCE6_7Protocol {
            var ko_hub: KoKernel
            init(vertex: KoKernel) { self.ko_hub = vertex }
            func ko_getConfig(format field: CGFloat, controller desc: String, completion: @escaping (Bool) -> Void) {}
        }
        """.write(to: dir.appendingPathComponent("KoRCE6_7.swift"), atomically: true, encoding: .utf8)

        let layout = KoRegroupExistingLayoutReader.read(directory: dir, kernelSource: kernel)
        let cls = try XCTUnwrap(layout.classes.first { $0.className == "KoRCE6_7" })
        XCTAssertEqual(cls.koKernelHolderName, "ko_ce6_7")
        XCTAssertEqual(cls.holderProtocolName, "KoRCE6_7Protocol")
    }

    func testProtocolHolderClassSkipsNewWrap() {
        let cls = KoRegroupClassPlan(
            index: 0,
            className: "KoRCE6_7",
            fileName: "KoRCE6_7.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_hub",
            initParamName: "vertex",
            koKernelHolderName: "ko_ce6_7",
            hostContainer: nil,
            visibility: nil,
            superclass: "NSObject",
            protocols: ["KoRCE6_7Protocol"],
            holderProtocolName: "KoRCE6_7Protocol",
            methods: [
                KoRegroupMethodPlan(
                    method: KoRegroupExtractedMethod(
                        name: "ko_getConfig",
                        uniqueKey: "ko_getConfig",
                        file: "KoRCE6_7.swift",
                        sourceText: "",
                        signatureText: "func ko_getConfig(format field: CGFloat, controller desc: String, completion: @escaping (Bool) -> Void)",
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
                        extendedType: "KoRCE6_7",
                        inExtension: false
                    ),
                    classIndex: 0,
                    wrapStyle: .direct,
                    syntheticParams: [],
                    comment: nil
                )
            ],
            imports: []
        )
        var usage = KoParamUseTemplateUsage(maxPerTemplate: 99)
        let plan = KoRegroupWrapPlanner.plan(classes: [cls], seed: 1, templateUsage: &usage)
        XCTAssertEqual(plan.wrappedCount, 0)
        XCTAssertTrue(plan.redirects.isEmpty)
    }

    func testWrapRoutingUsesKernelSharedHolderForConcreteInstance() {
        let cls = KoRegroupClassPlan(
            index: 0,
            className: "KoREB0_8",
            fileName: "KoREB0_8.swift",
            typeKind: .class,
            form: .instance,
            koSingletonName: "ko_shared",
            koKernelPropertyName: "ko_ref",
            initParamName: "queue",
            koKernelHolderName: "ko_eb0_8",
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [
                KoRegroupMethodPlan(
                    method: KoRegroupExtractedMethod(
                        name: "ko_getConfig",
                        uniqueKey: "ko_getConfig",
                        file: "KoREB0_8.swift",
                        sourceText: "",
                        signatureText: "func ko_getConfig(format field: CGFloat, controller desc: String, completion: @escaping (Bool) -> Void)",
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
                        extendedType: "KoREB0_8",
                        inExtension: false
                    ),
                    classIndex: 0,
                    wrapStyle: .newWrapper,
                    syntheticParams: [
                        KoParamSpec(
                            label: "action",
                            name: "enumType",
                            typeText: "String",
                            defaultValue: "\"E8\"",
                            isSynthetic: true,
                            isClosure: false,
                            isInout: false,
                            useStatements: []
                        )
                    ],
                    comment: nil
                )
            ],
            imports: []
        )
        let routing = KoRegroupWrapPlanner.buildRouting(from: [cls])
        guard let route = routing["ko_getConfigNew"] else {
            return XCTFail("missing ko_getConfigNew route")
        }
        XCTAssertEqual(route.accessPath, "KoKernel.ko_shared.ko_eb0_8")
    }

    func testRoutingCallSyncFixesTypeQualifiedInstanceWrapperCall() {
        let routing: [String: KoRegroupMethodRoute] = [
            "ko_getConfigNew": KoRegroupMethodRoute(
                methodName: "ko_getConfigNew",
                className: "KoRCE6_7",
                accessPath: "KoKernel.ko_shared.ko_ce6_7",
                form: .instance,
                wrapStyle: .newWrapper,
                syntheticParams: [],
                originalParams: []
            )
        ]
        let source = """
        func ko_autoLogin() {
            KoRCE6_7.ko_getConfigNew(format: 4.30, controller: "8F", action: "E8") { _ in }
        }
        """
        let synced = KoRegroupRoutingCallSync.sync(
            source: source,
            fileName: "Test.swift",
            routing: routing
        )
        XCTAssertTrue(synced.contains("KoKernel.ko_shared.ko_ce6_7.ko_getConfigNew"), synced)
        XCTAssertFalse(synced.contains("KoRCE6_7.ko_getConfigNew"))
    }
}
