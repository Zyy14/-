import Foundation

/// regroup phase=wrap 独立规划：`ko_xNew` 增参包装，原 `ko_x` 不动；全局按配置比例抽样。
enum KoRegroupWrapPlanner {
    /// `ko_xNew` 增参包装暂禁；tuple bundle 调用点 sync 待后续统一方案替代。
    private static let newWrapperEnabled = false

    struct PlanResult {
        let classes: [KoRegroupClassPlan]
        let routing: [String: KoRegroupMethodRoute]
        let redirects: [String: String]
        let wrappedCount: Int
        let selectPercent: Int
        let eligibleCount: Int
    }

    static func plan(
        classes: [KoRegroupClassPlan],
        seed: UInt64,
        templateUsage: inout KoParamUseTemplateUsage
    ) -> PlanResult {
        guard newWrapperEnabled else {
            _ = seed
            _ = templateUsage
            return PlanResult(
                classes: classes,
                routing: buildRouting(from: classes),
                redirects: [:],
                wrappedCount: 0,
                selectPercent: 0,
                eligibleCount: 0
            )
        }

        let batch = KoAstConfig.shared.transformRegroup.wrapBatch
        var rng = KoSeededRNG(seed: seed)
        let minP = min(batch.minSelectPercent, batch.maxSelectPercent)
        let maxP = max(batch.minSelectPercent, batch.maxSelectPercent)
        let selectPercent = minP == maxP ? minP : minP + rng.nextInt(upperBound: maxP - minP + 1)

        var allNames = Set<String>()
        for cls in classes {
            for m in cls.methods { allNames.insert(m.method.name) }
        }

        struct Candidate {
            let classIndex: Int
            let methodIndex: Int
        }
        var candidates: [Candidate] = []
        for (ci, cls) in classes.enumerated() {
            for (mi, mp) in cls.methods.enumerated() {
                guard isEligible(mp, in: cls, allClasses: classes) else { continue }
                let wrapper = KoRegroupWrapNaming.wrapperName(for: mp.method.name)
                guard !allNames.contains(wrapper) else { continue }
                candidates.append(Candidate(classIndex: ci, methodIndex: mi))
            }
        }

        let pickCount: Int = {
            guard !candidates.isEmpty else { return 0 }
            let raw = candidates.count * selectPercent / 100
            return min(candidates.count, max(1, raw))
        }()
        let picked = Set(
            rng.shuffled(candidates)
                .prefix(pickCount)
                .map { "\($0.classIndex):\($0.methodIndex)" }
        )

        var updated = classes
        var wrappedCount = 0
        var redirects: [String: String] = [:]

        for (ci, cls) in classes.enumerated() {
            var methodPlans: [KoRegroupMethodPlan] = []
            for (mi, mp) in cls.methods.enumerated() {
                guard picked.contains("\(ci):\(mi)") else {
                    methodPlans.append(mp)
                    continue
                }
                let koReceiver = koReceiverPrefix(
                    form: cls.form,
                    kernelProperty: cls.koKernelPropertyName,
                    holderName: cls.koKernelHolderName
                )
                let synthetic = KoParamSyntheticBuilder.makeSyntheticParamsForMethod(
                    methodName: mp.method.name,
                    params: mp.method.params,
                    localNames: mp.method.localNames,
                    maxTotalParams: KoRegroupParamLimits.maxPublicParamCount,
                    minimumAdd: 1,
                    maxAddCap: 3,
                    usage: &templateUsage,
                    insertProbabilityPercent: 100,
                    koReceiver: koReceiver,
                    rng: &rng
                )
                if synthetic.isEmpty {
                    methodPlans.append(mp)
                    continue
                }
                wrappedCount += 1
                let wrapper = KoRegroupWrapNaming.wrapperName(for: mp.method.name)
                redirects[mp.method.name] = wrapper
                methodPlans.append(
                    KoRegroupMethodPlan(
                        method: mp.method,
                        classIndex: mp.classIndex,
                        wrapStyle: .newWrapper,
                        syntheticParams: synthetic,
                        comment: mp.comment
                    )
                )
            }
            updated[ci] = KoRegroupClassPlan(
                index: cls.index,
                className: cls.className,
                fileName: cls.fileName,
                typeKind: cls.typeKind,
                form: cls.form,
                koSingletonName: cls.koSingletonName,
                koKernelPropertyName: cls.koKernelPropertyName,
                initParamName: cls.initParamName,
                koKernelHolderName: cls.koKernelHolderName,
                hostContainer: cls.hostContainer,
                visibility: cls.visibility,
                superclass: cls.superclass,
                protocols: cls.protocols,
                holderProtocolName: cls.holderProtocolName,
                methods: methodPlans,
                imports: cls.imports
            )
        }

        let routing = buildRouting(from: updated)
        return PlanResult(
            classes: updated,
            routing: routing,
            redirects: redirects,
            wrappedCount: wrappedCount,
            selectPercent: selectPercent,
            eligibleCount: candidates.count
        )
    }

    private static func isEligible(
        _ plan: KoRegroupMethodPlan,
        in cls: KoRegroupClassPlan,
        allClasses: [KoRegroupClassPlan]
    ) -> Bool {
        let method = plan.method
        guard plan.wrapStyle == .direct else { return false }
        guard method.name.hasPrefix("ko_") else { return false }
        if method.name.hasSuffix("Impl") { return false }
        if method.hasObjcAttribute || method.name.hasPrefix("ko_objc_") { return false }
        if KoStorageCallLiteralPolicy.isStorageSyncMethod(method.name) { return false }
        if isShadowedByNestedImplementation(method, host: cls, allClasses: allClasses) { return false }
        // KoKernel 以 protocol 类型持有实例时，*New 无法经 protocol 调用，也不改 protocol 声明。
        if cls.holderProtocolName != nil { return false }
        return true
    }

    /// 同文件 nested 类型已有同名实现时，跳过 host 上的纯转发方法。
    private static func isShadowedByNestedImplementation(
        _ method: KoRegroupExtractedMethod,
        host: KoRegroupClassPlan,
        allClasses: [KoRegroupClassPlan]
    ) -> Bool {
        let nestedInFile = allClasses.filter {
            $0.fileName == host.fileName && $0.className != host.className && $0.hostContainer != nil
        }
        guard nestedInFile.contains(where: { nested in
            nested.methods.contains { $0.method.name == method.name }
        }) else { return false }
        let body = method.bodyText
        if body.contains("ko-split:") { return false }
        let lines = body
            .components(separatedBy: .newlines)
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty && !$0.hasPrefix("//") }
        return lines.count <= 2
    }

    static func buildRouting(from classes: [KoRegroupClassPlan]) -> [String: KoRegroupMethodRoute] {
        var routing: [String: KoRegroupMethodRoute] = [:]
        for cls in classes {
            let access = accessPath(for: cls)
            for plan in cls.methods {
                let name = plan.method.name
                routing[name] = KoRegroupMethodRoute(
                    methodName: name,
                    className: cls.className,
                    accessPath: access,
                    form: cls.form,
                    wrapStyle: .direct,
                    syntheticParams: [],
                    originalParams: plan.method.params
                )
                guard plan.wrapStyle == .newWrapper else { continue }
                let wrapper = KoRegroupWrapNaming.wrapperName(for: name)
                routing[wrapper] = KoRegroupMethodRoute(
                    methodName: wrapper,
                    className: cls.className,
                    accessPath: access,
                    form: cls.form,
                    wrapStyle: .newWrapper,
                    syntheticParams: plan.syntheticParams,
                    originalParams: plan.method.params
                )
            }
        }
        return routing
    }

    private static func accessPath(for cls: KoRegroupClassPlan) -> String {
        KoRegroupHolderAccess.methodAccessPath(for: cls)
    }

    private static func koReceiverPrefix(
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
}
