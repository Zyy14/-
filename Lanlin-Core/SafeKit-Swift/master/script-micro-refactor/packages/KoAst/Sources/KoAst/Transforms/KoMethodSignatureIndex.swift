import Foundation

/// 从当前源码中的 `ko_*` 方法声明构建「调用点同步」目录（保留 static / 多类型重载）。
enum KoMethodSignatureIndex {
    static func buildCatalog(
        from methods: [KoCollectedMethod],
        augmentPlans: [KoParamTransformPlan] = []
    ) -> KoCallSitePlanCatalog {
        let augmentByName = Dictionary(grouping: augmentPlans.filter { plan in
            if case .augment = plan.mode { return plan.changed }
            return false
        }, by: \.methodName)
        let candidates = methods.filter {
            !$0.hasObjcAttribute && !$0.isOverride && !$0.name.hasSuffix("Impl")
                && !KoCallSiteSyncExclusions.methodNames.contains($0.name)
        }
        var grouped: [String: [KoCollectedMethod]] = [:]
        for method in candidates {
            grouped[method.name, default: []].append(method)
        }

        var byName: [String: [KoParamTransformPlan]] = [:]
        for (name, variants) in grouped {
            let plans = variants.map { method in
                let params = callSiteParams(from: method.params, methodName: name)
                let original = originalParamsForSync(
                    method: method,
                    currentParams: params,
                    augmentVariants: augmentByName[name] ?? []
                )
                return KoParamTransformPlan(
                    methodName: name,
                    originalParams: original,
                    params: params,
                    mode: .syncSignature,
                    isStatic: method.isStatic,
                    isPriorityBatch: false,
                    unwrapStatements: [],
                    wrappedSourceParams: []
                ).withRecordedArgumentMapping()
            }
            if !plans.isEmpty {
                byName[name] = plans
            }
        }
        return KoCallSitePlanCatalog(byName: byName)
    }

    private static func originalParamsForSync(
        method: KoCollectedMethod,
        currentParams: [KoParamSpec],
        augmentVariants: [KoParamTransformPlan]
    ) -> [KoParamSpec] {
        let pool = augmentVariants.filter { $0.isStatic == method.isStatic }
        let candidates = pool.isEmpty ? augmentVariants : pool
        if let match = candidates.first(where: { plan in
            plan.originalParams.filter { !$0.isClosure }.count
                == currentParams.filter { !$0.isClosure }.count
        }) {
            return match.originalParams
        }
        if let any = candidates.first {
            return any.originalParams
        }
        return method.params
    }

    private static func callSiteParams(from params: [KoParamSpec], methodName: String) -> [KoParamSpec] {
        params.map { spec in
            guard !spec.isClosure else { return spec }
            if let dv = spec.defaultValue, !dv.isEmpty {
                return spec
            }
            let literal = KoParamLiteralDefaults.literalForCallFill(
                forTypeText: spec.typeText,
                seed: fnv(methodName, spec.name)
            )
            return KoParamSpec(
                label: spec.label,
                name: spec.name,
                typeText: spec.typeText,
                defaultValue: literal,
                isSynthetic: false,
                isClosure: false,
                isInout: spec.isInout,
                useStatements: []
            )
        }
    }

    private static func fnv(_ method: String, _ param: String) -> UInt64 {
        var hash: UInt64 = 0xCBF2_9CE4_8422_2325
        for byte in (method + "|" + param).utf8 {
            hash ^= UInt64(byte)
            hash &*= 0x0000_0100_0000_01B3
        }
        return hash
    }
}
