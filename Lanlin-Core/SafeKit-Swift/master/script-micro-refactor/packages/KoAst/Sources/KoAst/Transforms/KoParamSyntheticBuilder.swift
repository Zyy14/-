import Foundation

/// regroup syntheticParams 与 params augment 共用的 synthetic 形参生成。
enum KoParamSyntheticBuilder {
    /// 方法距离参数总数上限还剩多少空位（含 closure）。
    static func syntheticRoom(for params: [KoParamSpec], maxTotalParams: Int) -> Int {
        max(0, maxTotalParams - params.count)
    }

    /// 在 `room` 内随机选取新增 synthetic 个数；`minimum` 为 0 时允许不增参。
    static func pickAddCount(
        room: Int,
        minimum: Int,
        cap: Int,
        rng: inout KoSeededRNG
    ) -> Int {
        guard room > 0 else { return 0 }
        let upper = min(room, max(1, cap))
        let lower = min(max(0, minimum), upper)
        guard lower < upper else { return lower }
        return lower + rng.nextInt(upperBound: upper - lower + 1)
    }

    static func makeSyntheticParam(
        usedLabels: inout Set<String>,
        usedNames: inout Set<String>,
        forbidden: Set<String>,
        rng: inout KoSeededRNG
    ) -> KoParamSpec {
        let kind = KoBasicParamType.allCases[rng.nextInt(upperBound: KoBasicParamType.allCases.count)]
        let internalName = KoParamNamePool.pickInternalName(used: &usedNames, forbidden: forbidden, rng: &rng)
        let label = KoParamNamePool.pickLabel(used: &usedLabels, forbidden: forbidden, rng: &rng)
        return KoParamSpec(
            label: label,
            name: internalName,
            typeText: kind.typeText,
            defaultValue: kind.callLiteral(rng: &rng),
            isSynthetic: true,
            isClosure: false,
            isInout: false,
            useStatements: []
        )
    }

    /// 生成 `count` 个 synthetic 形参（不含原有参数）。
    static func makeSyntheticParams(
        count: Int,
        existingParams: [KoParamSpec],
        localNames: Set<String>,
        rng: inout KoSeededRNG
    ) -> [KoParamSpec] {
        guard count > 0 else { return [] }
        var usedLabels = Set<String>()
        var usedNames = Set<String>()
        var forbidden = localNames
        for param in existingParams {
            forbidden.insert(param.name)
            usedNames.insert(param.name)
            if param.label != "_" {
                forbidden.insert(param.label)
                usedLabels.insert(param.label)
            }
        }
        var result: [KoParamSpec] = []
        for _ in 0..<count {
            result.append(
                makeSyntheticParam(
                    usedLabels: &usedLabels,
                    usedNames: &usedNames,
                    forbidden: forbidden,
                    rng: &rng
                )
            )
        }
        return result
    }

    static func insertSynthetic(
        _ synthetic: [KoParamSpec],
        into params: [KoParamSpec],
        rng: inout KoSeededRNG
    ) -> [KoParamSpec] {
        var result = params
        for item in synthetic {
            let index = result.isEmpty ? 0 : rng.nextInt(upperBound: result.count + 1)
            result.insert(item, at: index)
        }
        return result
    }

    /// 为指定方法增参：返回仅 synthetic 列表（regroup 包装用）。
    static func makeSyntheticParamsForMethod(
        methodName: String,
        params: [KoParamSpec],
        localNames: Set<String>,
        maxTotalParams: Int,
        minimumAdd: Int,
        maxAddCap: Int,
        usage: inout KoParamUseTemplateUsage,
        insertProbabilityPercent: Int,
        koReceiver: String = "",
        rng: inout KoSeededRNG
    ) -> [KoParamSpec] {
        let room = syntheticRoom(for: params, maxTotalParams: maxTotalParams)
        let count = pickAddCount(room: room, minimum: minimumAdd, cap: maxAddCap, rng: &rng)
        guard count > 0 else { return [] }
        var result = makeSyntheticParams(
            count: count,
            existingParams: params,
            localNames: localNames,
            rng: &rng
        )
        KoParamUseTemplateLoader.assignOneSyntheticUse(
            methodName: methodName,
            params: &result,
            usage: &usage,
            insertProbabilityPercent: insertProbabilityPercent,
            koReceiver: koReceiver,
            rng: &rng
        )
        return result
    }
}
