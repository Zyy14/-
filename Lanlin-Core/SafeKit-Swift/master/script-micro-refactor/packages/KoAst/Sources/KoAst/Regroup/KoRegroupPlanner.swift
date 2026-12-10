import Foundation

struct KoRegroupPlanner {
    let seed: UInt64
    let seedLabel: String
    let layer: Int
    let classCountRange: ClosedRange<Int>
    let hostContainer: KoRegroupHostContext?
    let wrapPolicy: KoRegroupWrapPolicy

    init(
        seed: UInt64,
        seedLabel: String,
        layer: Int = 1,
        classCountRange: ClosedRange<Int> = 8...30,
        hostContainer: KoRegroupHostContext? = nil,
        wrapPolicy: KoRegroupWrapPolicy = .random
    ) {
        self.seed = seed
        self.seedLabel = seedLabel
        self.layer = layer
        self.classCountRange = classCountRange
        self.hostContainer = hostContainer
        self.wrapPolicy = wrapPolicy
    }

    func build(
        methods: [KoRegroupExtractedMethod],
        delegateMethods: [KoRegroupExtractedMethod],
        templateUsage: inout KoParamUseTemplateUsage
    ) -> KoRegroupPlan {
        var rng = KoSeededRNG(seed: seed)
        let sync = KoRegroupSyncCluster.resolve(methods: methods, rng: &rng)
        let movable = sync.movable
        let anchorNames = sync.anchored
        let sameBucket = sync.sameBucket

        guard !movable.isEmpty else {
            return emptyPlan(anchorNames: anchorNames)
        }

        let rawCount = rng.nextInt(upperBound: classCountRange.count) + classCountRange.lowerBound
        let unitCount = KoRegroupMethodPairing.groupedUnits(from: movable).count
        let densityCap = max(1, unitCount / 2)
        let maxClasses = layer == 2 ? max(1, movable.count - 1) : movable.count
        let classCount = max(1, min(rawCount, maxClasses, densityCap))
        let buckets = assignBuckets(
            methods: movable,
            classCount: classCount,
            sameBucket: sameBucket,
            rng: &rng
        )

        var usedClassNames = Set<String>()
        var usedHolderNames = Set<String>()
        var usedKernelProps = Set<String>()
        var usedSingletonNames = Set<String>()
        var usedInitParams = Set<String>()

        var classes: [KoRegroupClassPlan] = []
        for (index, bucket) in buckets.enumerated() {
            let className = uniqueClassName(index: index, used: &usedClassNames, rng: &rng)
            let form = layer == 2
                ? pickFormForLayer2(index: index, classCount: buckets.count, bucket: bucket, rng: &rng)
                : pickForm(for: bucket, rng: &rng)
            let bucketNames = Set(bucket.map(\.name))
            let visibility: KoRegroupClassVisibility? = layer == 2
                ? (form == .instance ? .internal : .external)
                : nil
            let koSingleton = pickSingletonName(used: &usedSingletonNames, rng: &rng)
            let koKernelProp = pickKernelPropertyName(
                used: &usedKernelProps,
                rng: &rng,
                reserved: layer == 2 ? reservedKernelProperties(for: hostContainer) : []
            )
            let initParam = KoParamNamePool.pickInternalName(used: &usedInitParams, rng: &rng)
            let holderName = form == .instance ? pickHolderName(className: className, used: &usedHolderNames, rng: &rng) : nil
            var typeKind = pickTypeKind(for: bucket, form: form, layer: layer, rng: &rng)
            let superclass = pickSystemSuperclass(form: form, typeKind: &typeKind, rng: &rng)
            var classImports = inferImports(for: bucket)
            if let spec = KoRegroupSystemSuperclass.spec(for: superclass) {
                classImports.formUnion(spec.extraImports)
            }

            var methodPlans: [KoRegroupMethodPlan] = []
            for method in bucket {
                let wrap: KoRegroupWrapStyle
                if method.hasObjcAttribute || method.name.hasPrefix("ko_objc_") {
                    wrap = .direct
                } else {
                    wrap = pickWrapStyle(
                        rng: &rng,
                        hasReturn: method.returnTypeText != nil,
                        method: method,
                        bucketNames: bucketNames
                    )
                }
                let koReceiver = koReceiverPrefix(
                    form: form,
                    kernelProperty: koKernelProp,
                    holderName: holderName
                )
                var synthetic = wrap == .syntheticParams
                    ? makeSyntheticParams(
                        for: method,
                        koReceiver: koReceiver,
                        rng: &rng,
                        usage: &templateUsage
                    )
                    : []
                var resolvedWrap = wrap
                if wrap == .syntheticParams, synthetic.isEmpty {
                    resolvedWrap = method.returnTypeText != nil ? .implWrapper : .direct
                    synthetic = []
                }
                let comment = commentFor(method: method, form: form)
                methodPlans.append(
                    KoRegroupMethodPlan(
                        method: method,
                        classIndex: index,
                        wrapStyle: resolvedWrap,
                        syntheticParams: synthetic,
                        comment: comment
                    )
                )
            }

            let targetFile = layer == 2 ? (hostContainer?.fileName ?? "\(className).swift") : "\(className).swift"
            classes.append(
                KoRegroupClassPlan(
                    index: index,
                    className: className,
                    fileName: targetFile,
                    typeKind: typeKind,
                    form: form,
                    koSingletonName: koSingleton,
                    koKernelPropertyName: koKernelProp,
                    initParamName: initParam,
                    koKernelHolderName: holderName,
                    hostContainer: hostContainer,
                    visibility: visibility,
                    superclass: superclass,
                    protocols: [],
                    holderProtocolName: nil,
                    methods: methodPlans,
                    imports: classImports
                )
            )
        }

        if layer == 1 {
            KoRegroupProtocolHolder.apply(to: &classes, layer: layer, rng: &rng)
        }

        let delegateClasses: [KoRegroupDelegateClassPlan]
        if layer == 1 {
            delegateClasses = buildDelegatePlans(
                delegateMethods: delegateMethods,
                rng: &rng,
                usedClassNames: &usedClassNames,
                usedHolderNames: &usedHolderNames,
                usedKernelProps: &usedKernelProps,
                usedSingletonNames: &usedSingletonNames,
                usedInitParams: &usedInitParams
            )
        } else {
            delegateClasses = []
        }

        var routing: [String: KoRegroupMethodRoute] = [:]
        for cls in classes {
            let access = accessPath(for: cls)
            for plan in cls.methods where Self.shouldPublishRoute(plan, classPlan: cls) {
                routing[plan.method.name] = KoRegroupMethodRoute(
                    methodName: plan.method.name,
                    className: cls.className,
                    accessPath: access,
                    form: cls.form,
                    wrapStyle: plan.wrapStyle,
                    syntheticParams: plan.syntheticParams,
                    originalParams: plan.method.params
                )
            }
        }
        Self.publishPublicCompanionRoutes(&routing)

        let objcRouting = layer == 1 ? buildObjcRouting(classes: classes) : [:]
        let containerPatches = buildContainerPatches(classes: classes)

        return KoRegroupPlan(
            seedLabel: seedLabel,
            seedValue: seed,
            layer: layer,
            classCount: classes.count,
            classes: classes,
            methodRouting: routing,
            objcMethodRouting: objcRouting,
            delegateClasses: delegateClasses,
            anchorMethods: anchorNames,
            containerPatches: containerPatches,
            hostFacadePatches: []
        )
    }

    static func buildLayer2(
        groupedMethods: [String: [KoRegroupExtractedMethod]],
        hostContexts: [String: KoRegroupHostContext],
        seed: UInt64,
        seedLabel: String,
        classCountRange: ClosedRange<Int>,
        existingClassNames: Set<String> = [],
        templateUsage: inout KoParamUseTemplateUsage,
        wrapPolicy: KoRegroupWrapPolicy = .random
    ) -> KoRegroupPlan {
        var mergedClasses: [KoRegroupClassPlan] = []
        var mergedRouting: [String: KoRegroupMethodRoute] = [:]
        var mergedAnchors = Set<String>()
        var mergedPatches: [KoRegroupContainerPatch] = []
        var usedClassNames = existingClassNames
        var classIndex = 0

        let sortedParents = groupedMethods.keys.sorted()
        for (parentIndex, parentName) in sortedParents.enumerated() {
            guard let methods = groupedMethods[parentName], methods.count >= 3,
                  let host = hostContexts[parentName] else { continue }

            var units = KoRegroupMethodPairing.groupedUnits(from: methods)
            let layerSeed = seed &+ UInt64(parentIndex &+ 1) &* 0x9E3779B97F4A7C15
            var rng = KoSeededRNG(seed: layerSeed)
            _ = units.remove(at: rng.nextInt(upperBound: units.count))
            let movable = units.flatMap { $0 }
            guard movable.count >= 2 else { continue }

            let planner = KoRegroupPlanner(
                seed: layerSeed,
                seedLabel: "\(seedLabel):L2:\(parentName)",
                layer: 2,
                classCountRange: classCountRange,
                hostContainer: host,
                wrapPolicy: wrapPolicy
            )
            let subPlan = planner.build(methods: movable, delegateMethods: [], templateUsage: &templateUsage)
            guard !subPlan.classes.isEmpty else { continue }

            for cls in subPlan.classes {
                let uniqueName = uniquifyClassName(cls.className, used: &usedClassNames)
                let holderName = cls.koKernelHolderName.map { existing in
                    uniqueName == cls.className
                        ? existing
                        : KoRegroupHolderAccess.holderPropertyName(forClassName: uniqueName)
                }
                mergedClasses.append(
                    KoRegroupClassPlan(
                        index: classIndex,
                        className: uniqueName,
                        fileName: host.fileName,
                        typeKind: cls.typeKind,
                        form: cls.form,
                        koSingletonName: cls.koSingletonName,
                        koKernelPropertyName: cls.koKernelPropertyName,
                        initParamName: cls.initParamName,
                        koKernelHolderName: holderName,
                        hostContainer: cls.hostContainer,
                        visibility: cls.visibility,
                        superclass: cls.superclass,
                        protocols: cls.protocols,
                        holderProtocolName: cls.holderProtocolName,
                        methods: cls.methods,
                        imports: cls.imports
                    )
                )
                classIndex += 1
                let access = plannerAccessPath(for: mergedClasses.last!)
                for plan in cls.methods where Self.shouldPublishRoute(plan, classPlan: cls) {
                    let incoming = KoRegroupMethodRoute(
                        methodName: plan.method.name,
                        className: uniqueName,
                        accessPath: access,
                        form: cls.form,
                        wrapStyle: plan.wrapStyle,
                        syntheticParams: plan.syntheticParams,
                        originalParams: plan.method.params
                    )
                    if let existing = mergedRouting[plan.method.name] {
                        mergedRouting[plan.method.name] = KoRegroupRoutingMerge.prefer(
                            existing: existing,
                            incoming: incoming
                        )
                    } else {
                        mergedRouting[plan.method.name] = incoming
                    }
                }
            }
            mergedAnchors.formUnion(subPlan.anchorMethods)
        }
        Self.publishPublicCompanionRoutes(&mergedRouting)

        mergedPatches = buildLayer2ContainerPatches(classes: mergedClasses)
        let facadePatches = buildLayer2HostFacadePatches(classes: mergedClasses, routing: mergedRouting)

        return KoRegroupPlan(
            seedLabel: seedLabel,
            seedValue: seed,
            layer: 2,
            classCount: mergedClasses.count,
            classes: mergedClasses,
            methodRouting: mergedRouting,
            objcMethodRouting: [:],
            delegateClasses: [],
            anchorMethods: mergedAnchors,
            containerPatches: mergedPatches,
            hostFacadePatches: facadePatches
        )
    }

    private static func buildLayer2ContainerPatches(classes: [KoRegroupClassPlan]) -> [KoRegroupContainerPatch] {
        var grouped: [String: KoRegroupContainerPatch] = [:]
        for cls in classes where cls.form == .instance {
            guard let holder = cls.koKernelHolderName, let host = cls.hostContainer else { continue }
            switch host.form {
            case .staticMethods:
                var parentPatch = grouped[host.className] ?? KoRegroupContainerPatch(
                    containerClassName: host.className,
                    fileName: host.fileName,
                    holderAssignments: []
                )
                let parentAssignment = KoRegroupHolderAssignment(
                    holder: "static \(holder)",
                    className: cls.className,
                    initParam: cls.initParamName,
                    kernelRef: KoRegroupKernelBridge.kernelRef(for: .singletonLazyProperty)
                )
                if !parentPatch.holderAssignments.contains(where: { $0.holder == "static \(holder)" }) {
                    parentPatch.holderAssignments.append(parentAssignment)
                }
                grouped[host.className] = parentPatch

                var kernelPatch = grouped["KoKernel"] ?? KoRegroupContainerPatch(
                    containerClassName: "KoKernel",
                    fileName: "KoKernel.swift",
                    holderAssignments: []
                )
                let kernelAssignment = KoRegroupHolderAssignment(
                    holder: "\(host.className).\(holder)",
                    className: cls.className,
                    initParam: cls.initParamName,
                    kernelRef: KoRegroupKernelBridge.kernelRef(for: .kernelDirectInit)
                )
                if !kernelPatch.holderAssignments.contains(where: { $0.holder == "\(host.className).\(holder)" }) {
                    kernelPatch.holderAssignments.append(kernelAssignment)
                }
                grouped["KoKernel"] = kernelPatch
            default:
                var patch = grouped[host.className] ?? KoRegroupContainerPatch(
                    containerClassName: host.className,
                    fileName: host.fileName,
                    holderAssignments: []
                )
                let assignment = KoRegroupHolderAssignment(
                    holder: holder,
                    className: cls.className,
                    initParam: cls.initParamName,
                    kernelRef: KoRegroupKernelBridge.kernelRefForNestedHolder(on: host)
                )
                if !patch.holderAssignments.contains(where: { $0.holder == holder }) {
                    patch.holderAssignments.append(assignment)
                }
                grouped[host.className] = patch
            }
        }
        return Array(grouped.values)
    }

    private static func uniquifyClassName(_ name: String, used: inout Set<String>) -> String {
        guard used.contains(name) else {
            used.insert(name)
            return name
        }
        var suffix = 1
        while used.contains("\(name)_\(suffix)") {
            suffix += 1
        }
        let unique = "\(name)_\(suffix)"
        used.insert(unique)
        return unique
    }

    private static func facadeAvailabilityAttributes(for plan: KoRegroupMethodPlan) -> [String] {
        []
    }

    private static func buildLayer2HostFacadePatches(
        classes: [KoRegroupClassPlan],
        routing: [String: KoRegroupMethodRoute]
    ) -> [KoRegroupHostFacadePatch] {
        var grouped: [String: KoRegroupHostFacadePatch] = [:]
        for cls in classes where cls.visibility == .internal {
            guard let holder = cls.koKernelHolderName, let host = cls.hostContainer else { continue }
            let isStaticHost = host.form == .staticMethods
            var patch = grouped[host.className] ?? KoRegroupHostFacadePatch(
                hostClassName: host.className,
                fileName: host.fileName,
                methods: []
            )
            for plan in cls.methods where shouldPublishRoute(plan, classPlan: cls) {
                guard !plan.method.name.hasSuffix("Impl") else { continue }
                let signature: String
                let callArgs: String
                if plan.wrapStyle == .direct, plan.syntheticParams.isEmpty {
                    let params = plan.method.params
                    signature = KoRegroupGenerator.declarationSignature(for: plan)
                    callArgs = KoRegroupHostFacadeBuilder.callArgs(fromDeclarationParams: params)
                } else {
                    signature = KoRegroupHostFacadeBuilder.publicSignature(for: plan)
                    callArgs = KoRegroupHostFacadeBuilder.callArgsFromSignature(signature)
                        .isEmpty
                        ? KoRegroupHostFacadeBuilder.callArgs(
                            for: plan,
                            classPlan: cls,
                            route: routing[plan.method.name]
                        )
                        : KoRegroupHostFacadeBuilder.callArgsFromSignature(signature)
                }
                let hasReturn = plan.method.returnTypeText != nil
                let availability = facadeAvailabilityAttributes(for: plan)
                let facade = KoRegroupHostFacadeMethod(
                    signature: signature,
                    holderName: holder,
                    callArgs: callArgs,
                    returnPrefix: hasReturn ? "return " : "",
                    isStatic: isStaticHost,
                    availabilityAttributes: availability
                )
                if let idx = patch.methods.firstIndex(where: { $0.signature == signature }) {
                    let existing = patch.methods[idx]
                    if callArgs.filter({ $0 == "," }).count > existing.callArgs.filter({ $0 == "," }).count {
                        patch.methods[idx] = facade
                    }
                } else {
                    patch.methods.append(facade)
                }
            }
            grouped[host.className] = patch
        }
        return Array(grouped.values)
    }

    private static func hostAccessPath(for host: KoRegroupHostContext) -> String {
        KoRegroupHolderAccess.hostAccessPrefix(for: host)
    }

    private static func plannerAccessPath(for cls: KoRegroupClassPlan) -> String {
        KoRegroupHolderAccess.methodAccessPath(for: cls)
    }

    private func emptyPlan(anchorNames: Set<String>) -> KoRegroupPlan {
        KoRegroupPlan(
            seedLabel: seedLabel,
            seedValue: seed,
            layer: layer,
            classCount: 0,
            classes: [],
            methodRouting: [:],
            objcMethodRouting: [:],
            delegateClasses: [],
            anchorMethods: anchorNames,
            containerPatches: [],
            hostFacadePatches: []
        )
    }

    private func assignBuckets(
        methods: [KoRegroupExtractedMethod],
        classCount: Int,
        sameBucket: Set<String>,
        rng: inout KoSeededRNG
    ) -> [[KoRegroupExtractedMethod]] {
        var buckets = Array(repeating: [KoRegroupExtractedMethod](), count: classCount)
        let units = KoRegroupMethodPairing.groupedUnits(from: methods)
        let clusterUnits = units.filter { unit in unit.contains(where: { sameBucket.contains($0.name) }) }
        let restUnits = units.filter { unit in !unit.contains(where: { sameBucket.contains($0.name) }) }

        if !clusterUnits.isEmpty {
            for unit in clusterUnits {
                buckets[0].append(contentsOf: unit)
            }
            if classCount == 1 { return buckets.filter { !$0.isEmpty } }
        }

        let restBucketCount = clusterUnits.isEmpty ? classCount : classCount - 1
        guard restBucketCount > 0, !restUnits.isEmpty else {
            return buckets.filter { !$0.isEmpty }
        }

        let startIndex = clusterUnits.isEmpty ? 0 : 1
        let distributed = KoRegroupBucketAllocator.assign(
            units: restUnits,
            bucketCount: restBucketCount,
            rng: &rng
        )
        for (offset, bucket) in distributed.enumerated() {
            buckets[startIndex + offset].append(contentsOf: bucket)
        }
        return buckets.filter { !$0.isEmpty }
    }

    private func buildContainerPatches(classes: [KoRegroupClassPlan]) -> [KoRegroupContainerPatch] {
        var grouped: [String: KoRegroupContainerPatch] = [:]
        for cls in classes where cls.form == .instance {
            guard let holder = cls.koKernelHolderName else { continue }
            let containerName: String
            let fileName: String
            let kernelRef: KoRegroupKernelRef
            if let host = cls.hostContainer {
                containerName = host.className
                fileName = host.fileName
                kernelRef = KoRegroupKernelBridge.kernelRefForNestedHolder(on: host)
            } else {
                containerName = "KoKernel"
                fileName = "KoKernel.swift"
                kernelRef = KoRegroupKernelBridge.kernelRef(for: .kernelDirectInit)
            }
            var patch = grouped[containerName] ?? KoRegroupContainerPatch(
                containerClassName: containerName,
                fileName: fileName,
                holderAssignments: []
            )
            let assignment = KoRegroupHolderAssignment(
                holder: holder,
                className: cls.className,
                propertyType: cls.holderProtocolName,
                initParam: cls.initParamName,
                kernelRef: kernelRef
            )
            if !patch.holderAssignments.contains(where: { $0.holder == holder }) {
                patch.holderAssignments.append(assignment)
            }
            grouped[containerName] = patch
        }
        return Array(grouped.values)
    }

    private func buildObjcRouting(classes: [KoRegroupClassPlan]) -> [String: KoRegroupObjcRoute] {
        var result: [String: KoRegroupObjcRoute] = [:]
        for cls in classes {
            let target: String
            let selectorType = cls.className
            switch cls.form {
            case .instance:
                guard let holder = cls.koKernelHolderName else { continue }
                if let host = cls.hostContainer, host.form == .instance, let kernelHolder = host.kernelHolderName {
                    target = "KoKernel.ko_shared.\(kernelHolder).\(holder)"
                } else if cls.hostContainer == nil {
                    target = "KoKernel.ko_shared.\(holder)"
                } else {
                    continue
                }
            case .singleton:
                target = "\(cls.className).\(cls.koSingletonName)"
            case .staticMethods:
                target = cls.className
            }
            for plan in cls.methods where plan.method.hasObjcAttribute || plan.method.name.hasPrefix("ko_objc_") {
                result[plan.method.name] = KoRegroupObjcRoute(
                    methodName: plan.method.name,
                    className: cls.className,
                    selectorType: selectorType,
                    targetAccessPath: target
                )
            }
        }
        return result
    }

    private func buildDelegatePlans(
        delegateMethods: [KoRegroupExtractedMethod],
        rng: inout KoSeededRNG,
        usedClassNames: inout Set<String>,
        usedHolderNames: inout Set<String>,
        usedKernelProps: inout Set<String>,
        usedSingletonNames: inout Set<String>,
        usedInitParams: inout Set<String>
    ) -> [KoRegroupDelegateClassPlan] {
        let grouped = Dictionary(grouping: delegateMethods, by: { $0.protocolName ?? "Unknown" })
        let protocolNames = rng.shuffled(grouped.keys.sorted())
        guard !protocolNames.isEmpty else { return [] }

        var chunks: [[String]] = []
        var index = 0
        while index < protocolNames.count {
            let remaining = protocolNames.count - index
            let size: Int
            if remaining == 1 {
                size = 1
            } else {
                size = rng.chance(50) ? 1 : min(2, remaining)
            }
            chunks.append(Array(protocolNames[index..<index + size]))
            index += size
        }

        var result: [KoRegroupDelegateClassPlan] = []
        for chunk in chunks {
            let className = uniqueClassName(index: 900 + result.count, used: &usedClassNames, rng: &rng)
            let koKernelProp = pickKernelPropertyName(used: &usedKernelProps, rng: &rng)
            let initParam = KoParamNamePool.pickInternalName(used: &usedInitParams, rng: &rng)
            let holderName = pickHolderName(className: className, used: &usedHolderNames, rng: &rng)

            var systemMethods: [KoRegroupDelegateMethodPlan] = []
            var imports = Set<String>(["import Foundation", "import UIKit"])
            for proto in chunk {
                guard let items = grouped[proto] else { continue }
                for item in items {
                    systemMethods.append(
                        KoRegroupDelegateMethodPlan(
                            protocolName: proto,
                            methodName: item.name,
                            signatureText: item.signatureText,
                            sourceText: item.sourceText,
                            logicMethod: delegateLogicMethod(for: item),
                            comment: "// regroup: delegate callback; keep handler alive via KoKernel.\(holderName)"
                        )
                    )
                    imports.formUnion(inferImports(for: [item]))
                }
            }

            result.append(
                KoRegroupDelegateClassPlan(
                    className: className,
                    fileName: "\(className).swift",
                    protocols: chunk,
                    koSingletonName: pickSingletonName(used: &usedSingletonNames, rng: &rng),
                    koKernelPropertyName: koKernelProp,
                    initParamName: initParam,
                    koKernelHolderName: holderName,
                    systemMethods: systemMethods,
                    imports: imports
                )
            )
        }
        return result
    }

    private func delegateLogicMethod(for item: KoRegroupExtractedMethod) -> String? {
        if KoRegroupDelegateHardcodedStub.matches(item) {
            return nil
        }
        let map: [String: String] = [
            "gestureRecognizerShouldBegin": "ko_gestureShouldBegin",
            "paymentQueue": "ko_iapQueueUpdatedTransactions",
            "productsRequest": "ko_iapHandleProductsResponse",
            "adjustAttributionChanged": "ko_handleAdjustAttribution",
            "webView": "ko_webNavigationDidFinish",
            "webViewWebContentProcessDidTerminate": "ko_webContentProcessDidTerminate",
            "userContentController": "ko_webDidReceiveScriptMessage",
        ]
        return map[item.name]
    }

    private func pickForm(for methods: [KoRegroupExtractedMethod], rng: inout KoSeededRNG) -> KoRegroupClassForm {
        let needsObjC = methods.contains { $0.hasObjcAttribute || $0.name.hasPrefix("ko_objc_") }
        let needsInstance = methods.contains(where: { $0.needsKernelInstance })
        if needsObjC || needsInstance {
            return rng.chance(70) ? .instance : .singleton
        }
        return KoRegroupClassForm.allCases[rng.nextInt(upperBound: KoRegroupClassForm.allCases.count)]
    }

    private func pickFormForLayer2(
        index: Int,
        classCount: Int,
        bucket: [KoRegroupExtractedMethod],
        rng: inout KoSeededRNG
    ) -> KoRegroupClassForm {
        if bucket.contains(where: { $0.needsKernelInstance }) {
            return .instance
        }
        if hostContainer?.form == .staticMethods {
            return index == 0 ? .singleton : (rng.chance(55) ? .singleton : .staticMethods)
        }
        let externalQuota = max(1, Int((Double(classCount) * 0.3).rounded()))
        if index < externalQuota {
            return rng.chance(55) ? .singleton : .staticMethods
        }
        return .instance
    }

    private func requiresClass(_ methods: [KoRegroupExtractedMethod]) -> Bool {
        methods.contains {
            $0.hasObjcAttribute
                || $0.name.hasPrefix("ko_objc_")
                || $0.isOverride
                || $0.bodyText.contains("[weak self")
                || $0.bodyText.contains("weak self,")
        }
    }

    private func feasibleTypeKinds(for form: KoRegroupClassForm) -> [KoRegroupTypeKind] {
        switch form {
        case .staticMethods:
            return [.class, .struct, .enum]
        case .singleton, .instance:
            return [.class, .struct]
        }
    }

    private func pickTypeKind(
        for methods: [KoRegroupExtractedMethod],
        form: KoRegroupClassForm,
        layer: Int,
        rng: inout KoSeededRNG
    ) -> KoRegroupTypeKind {
        if requiresClass(methods) { return .class }
        let feasible = feasibleTypeKinds(for: form)
        if feasible.count == 1 { return feasible[0] }
        if layer == 1 {
            return pickLayer1TypeKind(feasible: feasible, form: form, rng: &rng)
        }
        return pickLayer2TypeKind(feasible: feasible, form: form, rng: &rng)
    }

    private func pickLayer1TypeKind(
        feasible: [KoRegroupTypeKind],
        form: KoRegroupClassForm,
        rng: inout KoSeededRNG
    ) -> KoRegroupTypeKind {
        switch form {
        case .staticMethods:
            return weightedPick(from: feasible, weights: [.class: 70, .struct: 25, .enum: 5], rng: &rng)
        case .singleton, .instance:
            return weightedPick(from: feasible, weights: [.class: 85, .struct: 15, .enum: 0], rng: &rng)
        }
    }

    private func pickLayer2TypeKind(
        feasible: [KoRegroupTypeKind],
        form: KoRegroupClassForm,
        rng: inout KoSeededRNG
    ) -> KoRegroupTypeKind {
        switch form {
        case .staticMethods:
            return weightedPick(from: feasible, weights: [.class: 38, .struct: 50, .enum: 12], rng: &rng)
        case .singleton, .instance:
            return weightedPick(from: feasible, weights: [.class: 50, .struct: 50, .enum: 0], rng: &rng)
        }
    }

    private func pickSystemSuperclass(
        form: KoRegroupClassForm,
        typeKind: inout KoRegroupTypeKind,
        rng: inout KoSeededRNG
    ) -> String? {
        guard form != .instance else { return nil }

        let cfg = KoAstConfig.shared.transformRegroup.inheritSuperclass
        let minP = min(cfg.minSelectPercent, cfg.maxSelectPercent)
        let maxP = max(cfg.minSelectPercent, cfg.maxSelectPercent)
        let threshold: Int
        if minP == maxP {
            threshold = minP
        } else {
            threshold = rng.nextInt(upperBound: maxP - minP + 1) + minP
        }
        guard threshold > 0, rng.chance(threshold) else { return nil }

        let candidates = KoRegroupSystemSuperclass.eligible(form: form)
        guard let picked = KoRegroupSystemSuperclass.weightedPick(from: candidates, rng: &rng) else { return nil }
        if typeKind != .class {
            typeKind = .class
        }
        return picked.name
    }

    private func weightedPick(
        from feasible: [KoRegroupTypeKind],
        weights: [KoRegroupTypeKind: Int],
        rng: inout KoSeededRNG
    ) -> KoRegroupTypeKind {
        var pool: [KoRegroupTypeKind] = []
        for kind in feasible {
            let w = max(0, weights[kind] ?? 0)
            pool.append(contentsOf: Array(repeating: kind, count: w))
        }
        if pool.isEmpty { return feasible[0] }
        return pool[rng.nextInt(upperBound: pool.count)]
    }

    private func pickWrapStyle(
        rng: inout KoSeededRNG,
        hasReturn: Bool,
        method: KoRegroupExtractedMethod,
        bucketNames: Set<String>
    ) -> KoRegroupWrapStyle {
        if wrapPolicy == .directOnly { return .direct }
        if method.name.hasSuffix("Impl") { return .direct }
        let paramCount = method.params.count
        let canAddSynthetic = paramCount < KoRegroupParamLimits.maxPublicParamCount
        if let companion = KoRegroupMethodPairing.implCompanionName(for: method.name),
           bucketNames.contains(companion)
        {
            if canAddSynthetic, rng.chance(50) { return .syntheticParams }
            return .direct
        }
        let roll = rng.nextInt(upperBound: 100)
        if roll < 35 { return .direct }
        if canAddSynthetic {
            if roll < 65 { return .syntheticParams }
        } else if roll < 65 {
            return hasReturn ? .implWrapper : .direct
        }
        if roll < 85 { return .implWrapper }
        if hasReturn { return .implWrapper }
        return .direct
    }

    private func koReceiverPrefix(
        form: KoRegroupClassForm,
        kernelProperty: String,
        holderName: String?
    ) -> String {
        let holder = holderName ?? "ko_363_0"
        switch form {
        case .staticMethods:
            return "KoKernel.ko_shared.\(holder)"
        case .singleton, .instance:
            return "\(kernelProperty).\(holder)"
        }
    }

    private func makeSyntheticParams(
        for method: KoRegroupExtractedMethod,
        koReceiver: String,
        rng: inout KoSeededRNG,
        usage: inout KoParamUseTemplateUsage
    ) -> [KoParamSpec] {
        KoParamSyntheticBuilder.makeSyntheticParamsForMethod(
            methodName: method.name,
            params: method.params,
            localNames: method.localNames,
            maxTotalParams: KoRegroupParamLimits.maxPublicParamCount,
            minimumAdd: 1,
            maxAddCap: 3,
            usage: &usage,
            insertProbabilityPercent: KoAstConfig.shared.transformRegroup.paramUse.insertProbabilityPercent,
            koReceiver: koReceiver,
            rng: &rng
        )
    }

    private func commentFor(method: KoRegroupExtractedMethod, form: KoRegroupClassForm) -> String? {
        if method.needsKernelInstance && form == .staticMethods {
            return "regroup: accesses KoKernel instance state via KoKernel.shared"
        }
        return nil
    }

    private func uniqueClassName(index: Int, used: inout Set<String>, rng: inout KoSeededRNG) -> String {
        while true {
            let suffix = String(format: "%03X", rng.nextInt(upperBound: 0x1000))
            let name = "KoR\(suffix)_\(index)"
            if !used.contains(name) {
                used.insert(name)
                return name
            }
        }
    }

    private static let koPropertyPool = [
        "ko_host", "ko_ctx", "ko_core", "ko_root", "ko_base", "ko_link", "ko_ref", "ko_node", "ko_hub", "ko_bridge",
    ]

    private static let koSingletonPool = [
        "ko_shared", "ko_default", "ko_current", "ko_instance", "ko_live", "ko_active",
    ]

    private func pickKernelPropertyName(
        used: inout Set<String>,
        rng: inout KoSeededRNG,
        reserved: Set<String> = []
    ) -> String {
        let blocked = used.union(reserved)
        let candidates = Self.koPropertyPool.filter { !blocked.contains($0) }
        let picked = candidates.isEmpty ? "ko_host\(used.count)" : candidates[rng.nextInt(upperBound: candidates.count)]
        used.insert(picked)
        return picked
    }

    private func reservedKernelProperties(for host: KoRegroupHostContext?) -> Set<String> {
        guard let host else { return [] }
        return [host.kernelPropertyName]
    }

    private func pickSingletonName(used: inout Set<String>, rng: inout KoSeededRNG) -> String {
        let candidates = Self.koSingletonPool.filter { !used.contains($0) }
        let picked = candidates.isEmpty ? "ko_shared\(used.count)" : candidates[rng.nextInt(upperBound: candidates.count)]
        used.insert(picked)
        return picked
    }

    private func pickHolderName(className: String, used: inout Set<String>, rng: inout KoSeededRNG) -> String {
        let base = "ko_" + className.replacingOccurrences(of: "KoR", with: "").lowercased()
        var name = base
        var idx = 1
        while used.contains(name) {
            name = base + "\(idx)"
            idx += 1
        }
        used.insert(name)
        return name
    }

    private static func shouldPublishRoute(_ plan: KoRegroupMethodPlan, classPlan: KoRegroupClassPlan) -> Bool {
        let name = plan.method.name
        guard name.hasSuffix("Impl") else { return true }
        let wrapper = String(name.dropLast(4))
        return !classPlan.methods.contains { $0.method.name == wrapper }
    }

    /// When only `ko_setImpl` is routed, call sites still use `ko_set`.
    private static func publishPublicCompanionRoutes(_ routing: inout [String: KoRegroupMethodRoute]) {
        for (name, route) in routing {
            guard name.hasSuffix("Impl") else { continue }
            let publicName = String(name.dropLast(4))
            guard publicName.hasPrefix("ko_"), routing[publicName] == nil else { continue }
            guard route.form == .staticMethods || route.accessPath.contains(".") else { continue }
            routing[publicName] = KoRegroupMethodRoute(
                methodName: publicName,
                className: route.className,
                accessPath: route.accessPath,
                form: route.form,
                wrapStyle: route.wrapStyle,
                syntheticParams: route.syntheticParams,
                originalParams: route.originalParams
            )
        }
    }

    private func accessPath(for cls: KoRegroupClassPlan) -> String {
        KoRegroupHolderAccess.methodAccessPath(for: cls)
    }

    private func inferImports(for methods: [KoRegroupExtractedMethod]) -> Set<String> {
        var tokens = Set<String>()
        for method in methods {
            tokens.formUnion(scanTypes(in: method.sourceText))
            if method.sourceText.contains("CCCrypt") || method.sourceText.contains("kCC") {
                tokens.insert("CommonCrypto")
            }
        }
        return KoRegroupImportMap.imports(for: tokens)
    }

    private func scanTypes(in text: String) -> Set<String> {
        let known = [
            "UIView", "UIViewController", "WKWebView", "WKNavigation", "SKPaymentQueue", "SKPaymentTransaction",
            "SKProductsRequest", "SKProductsResponse", "ADJAttribution", "ADJEvent", "Adjust", "NWPathMonitor", "Notification",
            "DispatchQueue", "SVProgressHUD", "SFSafariViewController", "AppEvents", "ApplicationDelegate", "kCCDecrypt", "kCCEncrypt", "CCCrypt",
            "kCCKeySizeAES256", "kCCBlockSizeAES128", "kCCAlgorithmAES", "kCCOptionPKCS7Padding", "kCCOptionECBMode",
            "kCCSuccess", "CCOperation", "CCAlgorithm", "CCOptions",
            "KoKernel", "KoWebView", "KoProgressView",
            "KoResponseModel", "UIApplication", "UINavigationController", "UIScreenEdgePanGestureRecognizer",
            "WKScriptMessage", "WKUserContentController", "WKUserScript", "SKStoreReviewController", "UIWindowScene",
        ]
        return Set(known.filter { text.contains($0) })
    }
}

extension KoRegroupPlanner {
    static func buildObjcRouting(from classes: [KoRegroupClassPlan]) -> [String: KoRegroupObjcRoute] {
        var result: [String: KoRegroupObjcRoute] = [:]
        for cls in classes {
            let target: String
            let selectorType = cls.className
            switch cls.form {
            case .instance:
                guard let holder = cls.koKernelHolderName else { continue }
                if let host = cls.hostContainer, host.form == .instance, let kernelHolder = host.kernelHolderName {
                    target = "KoKernel.ko_shared.\(kernelHolder).\(holder)"
                } else if cls.hostContainer == nil {
                    target = "KoKernel.ko_shared.\(holder)"
                } else {
                    continue
                }
            case .singleton:
                target = "\(cls.className).\(cls.koSingletonName)"
            case .staticMethods:
                target = cls.className
            }
            for plan in cls.methods where plan.method.hasObjcAttribute || plan.method.name.hasPrefix("ko_objc_") {
                result[plan.method.name] = KoRegroupObjcRoute(
                    methodName: plan.method.name,
                    className: cls.className,
                    selectorType: selectorType,
                    targetAccessPath: target
                )
            }
        }
        return result
    }
}
