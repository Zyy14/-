import Foundation

struct KoParamTransformPlanner {
    let seed: UInt64
    let config: KoAstTransformParamsConfig

    init(seed: UInt64, config: KoAstTransformParamsConfig = KoAstConfig.shared.transformParams) {
        self.seed = seed
        self.config = config
    }

    func buildPlans(
        from methods: [KoCollectedMethod],
        phase: KoParamTransformPhase = .full
    ) -> (
        catalog: KoCallSitePlanCatalog,
        plans: [String: KoParamTransformPlan],
        templateUsage: KoParamUseTemplateUsage,
        stats: KoParamTransformPlannerStats
    ) {
        var rng = KoSeededRNG(seed: seed)
        var templateUsage = KoParamUseTemplateUsage(maxPerTemplate: config.paramUse.maxPerTemplateGroup)
        var plans: [String: KoParamTransformPlan] = [:]

        let regroupSyntheticWrapped = Self.regroupSyntheticWrappedMethodNames(from: methods)
        let eligible = methods
            .filter {
                !$0.hasObjcAttribute && !$0.isOverride && !$0.params.isEmpty
                    && !regroupSyntheticWrapped.contains($0.name)
            }
            .sorted { $0.name < $1.name }
        let wrapEligibleCount = eligible.filter(KoParamEligibility.canWrap).count
        guard !eligible.isEmpty else {
            return (.empty, plans, templateUsage, KoParamTransformPlannerStats(wrapEligibleCount: wrapEligibleCount))
        }

        switch phase {
        case .wrap:
            buildWrapPhasePlans(from: eligible, rng: &rng, plans: &plans)
        case .rename:
            buildRenamePhasePlans(
                from: eligible,
                rng: &rng,
                plans: &plans
            )
        case .augment:
            buildAugmentPhasePlans(
                from: eligible,
                regroupSyntheticWrapped: regroupSyntheticWrapped,
                rng: &rng,
                usage: &templateUsage,
                plans: &plans
            )
        case .shuffle:
            buildShufflePhasePlans(from: eligible, rng: &rng, usage: &templateUsage, plans: &plans)
        case .full:
            buildFullPhasePlans(
                from: eligible,
                rng: &rng,
                usage: &templateUsage,
                plans: &plans
            )
        }

        let catalog = KoCallSitePlanCatalog(byName: groupPlansByName(plans))
        let priorityBatchCount = plans.values.filter(\.isPriorityBatch).count
        let wrapPickedCount: Int? = phase == .wrap
            ? Set(plans.values.map(\.methodName)).count
            : nil
        let renamePool = eligible.filter { method in
            isRenameEligible(method, among: eligible)
        }
        let renameEligibleCount: Int? = phase == .rename ? renamePool.count : nil
        let renamePickedCount: Int? = phase == .rename
            ? Set(plans.values.map(\.methodName)).count
            : nil
        let augmentPool = eligible.filter { method in
            isAugmentEligible(method, among: eligible, regroupSyntheticWrapped: regroupSyntheticWrapped)
        }
        let augmentEligibleCount: Int? = phase == .augment ? augmentPool.count : nil
        let augmentPickedCount: Int? = phase == .augment
            ? Set(plans.values.map(\.methodName)).count
            : nil
        let shufflePool = eligible.filter { method in
            isShuffleEligible(method, among: eligible)
        }
        let shuffleEligibleCount: Int? = phase == .shuffle ? shufflePool.count : nil
        let shufflePickedCount: Int? = phase == .shuffle
            ? Set(plans.values.map(\.methodName)).count
            : nil
        return (
            catalog,
            plans,
            templateUsage,
            KoParamTransformPlannerStats(
                wrapEligibleCount: wrapEligibleCount,
                priorityBatchCount: priorityBatchCount,
                wrapPickedCount: wrapPickedCount,
                renameEligibleCount: renameEligibleCount,
                renamePickedCount: renamePickedCount,
                augmentEligibleCount: augmentEligibleCount,
                augmentPickedCount: augmentPickedCount,
                shuffleEligibleCount: shuffleEligibleCount,
                shufflePickedCount: shufflePickedCount
            )
        )
    }

    // MARK: - Phases

    private func buildWrapPhasePlans(
        from eligible: [KoCollectedMethod],
        rng: inout KoSeededRNG,
        plans: inout [String: KoParamTransformPlan]
    ) {
        let wrapPool = eligible.filter { KoParamEligibility.canWrap($0) && !Self.isAlreadyWrapped($0) }
        let pickedNames = pickWrapMethodNames(from: wrapPool, rng: &rng)
        for method in wrapPool where pickedNames.contains(method.name) {
            guard let plan = makeWrapPlan(for: method, rng: &rng), plan.changed else { continue }
            appendPlan(plan, for: method, to: &plans)
        }
    }

    /// wrap 阶段：仅从可包装方法里随机抽一批（至少 `minWrapPerRun`，不超过 `maxSelectPercent`），不是全量包装。
    private func pickWrapMethodNames(
        from wrapPool: [KoCollectedMethod],
        rng: inout KoSeededRNG
    ) -> Set<String> {
        guard !wrapPool.isEmpty else { return [] }
        let batchCfg = config.priorityBatch
        let minCount = max(1, min(batchCfg.minWrapPerRun, wrapPool.count))
        let maxByPercent = max(
            minCount,
            wrapPool.count * batchCfg.maxSelectPercent / 100
        )
        let maxCount = min(wrapPool.count, maxByPercent)
        let span = max(0, maxCount - minCount)
        let target = minCount + (span > 0 ? rng.nextInt(upperBound: span + 1) : 0)
        return Set(rng.shuffled(wrapPool).prefix(target).map(\.name))
    }

    private func buildRenamePhasePlans(
        from eligible: [KoCollectedMethod],
        rng: inout KoSeededRNG,
        plans: inout [String: KoParamTransformPlan]
    ) {
        let renamePool = eligible.filter { method in
            isRenameEligible(method, among: eligible)
        }
        let pickedNames = pickRenameMethodNames(from: renamePool, rng: &rng)
        for method in renamePool where pickedNames.contains(method.name) {
            guard let params = makeRenameOnlyParams(for: method, rng: &rng) else { continue }
            let plan = KoParamTransformPlan(
                methodName: method.name,
                originalParams: method.params,
                params: params,
                mode: .augment,
                isStatic: method.isStatic,
                isPriorityBatch: false,
                unwrapStatements: [],
                wrappedSourceParams: []
            )
            guard plan.changed else { continue }
            appendPlan(plan, for: method, to: &plans)
        }
    }

    /// rename 候选：未包装、非 Impl 伴生、至少有一个常规（非 closure）参数。
    private func isRenameEligible(
        _ method: KoCollectedMethod,
        among all: [KoCollectedMethod]
    ) -> Bool {
        guard !Self.isAlreadyWrapped(method) else { return false }
        guard !Self.isWrapImplCompanion(method, among: all) else { return false }
        return method.params.contains { !$0.isClosure }
    }

    /// rename 阶段：从可改名池随机抽一批（至少 `minRenamePerRun`，不超过 `maxSelectPercent`）。
    private func pickRenameMethodNames(
        from renamePool: [KoCollectedMethod],
        rng: inout KoSeededRNG
    ) -> Set<String> {
        guard !renamePool.isEmpty else { return [] }
        let batchCfg = config.renameBatch
        let minCount = max(1, min(batchCfg.minRenamePerRun, renamePool.count))
        let maxByPercent = max(
            minCount,
            renamePool.count * batchCfg.maxSelectPercent / 100
        )
        let maxCount = min(renamePool.count, maxByPercent)
        let span = max(0, maxCount - minCount)
        let target = minCount + (span > 0 ? rng.nextInt(upperBound: span + 1) : 0)
        return Set(rng.shuffled(renamePool).prefix(target).map(\.name))
    }

    private func buildAugmentPhasePlans(
        from eligible: [KoCollectedMethod],
        regroupSyntheticWrapped: Set<String>,
        rng: inout KoSeededRNG,
        usage: inout KoParamUseTemplateUsage,
        plans: inout [String: KoParamTransformPlan]
    ) {
        let augmentPool = eligible.filter { method in
            isAugmentEligible(method, among: eligible, regroupSyntheticWrapped: regroupSyntheticWrapped)
        }
        let pickedNames = pickAugmentMethodNames(from: augmentPool, rng: &rng)
        for method in augmentPool where pickedNames.contains(method.name) {
            guard let params = makeAugmentOnlyParams(for: method, rng: &rng, usage: &usage) else { continue }
            let plan = KoParamTransformPlan(
                methodName: method.name,
                originalParams: method.params,
                params: params,
                mode: .augment,
                isStatic: method.isStatic,
                isPriorityBatch: false,
                unwrapStatements: [],
                wrappedSourceParams: []
            )
            guard plan.changed else { continue }
            appendPlan(plan, for: method, to: &plans)
        }
    }

    /// augment 候选：可增参、未包装、非 Impl 伴生、非 regroup synthetic 包装、尚有 room。
    private func isAugmentEligible(
        _ method: KoCollectedMethod,
        among all: [KoCollectedMethod],
        regroupSyntheticWrapped: Set<String>
    ) -> Bool {
        guard KoParamEligibility.canAugment(method) else { return false }
        guard !Self.isAlreadyWrapped(method) else { return false }
        guard !Self.isWrapImplCompanion(method, among: all) else { return false }
        guard !regroupSyntheticWrapped.contains(method.name) else { return false }
        return KoParamSyntheticBuilder.syntheticRoom(
            for: method.params,
            maxTotalParams: config.maxSyntheticParamCountPerMethod
        ) > 0
    }

    /// augment 阶段：从可增参池随机抽一批（至少 `minAugmentPerRun`，不超过 `maxSelectPercent`）。
    private func pickAugmentMethodNames(
        from augmentPool: [KoCollectedMethod],
        rng: inout KoSeededRNG
    ) -> Set<String> {
        guard !augmentPool.isEmpty else { return [] }
        let batchCfg = config.augmentBatch
        let minCount = max(1, min(batchCfg.minAugmentPerRun, augmentPool.count))
        let maxByPercent = max(
            minCount,
            augmentPool.count * batchCfg.maxSelectPercent / 100
        )
        let maxCount = min(augmentPool.count, maxByPercent)
        let span = max(0, maxCount - minCount)
        let target = minCount + (span > 0 ? rng.nextInt(upperBound: span + 1) : 0)
        return Set(rng.shuffled(augmentPool).prefix(target).map(\.name))
    }

    private func buildShufflePhasePlans(
        from eligible: [KoCollectedMethod],
        rng: inout KoSeededRNG,
        usage: inout KoParamUseTemplateUsage,
        plans: inout [String: KoParamTransformPlan]
    ) {
        let shufflePool = eligible.filter { method in
            isShuffleEligible(method, among: eligible)
        }
        let pickedNames = pickShuffleMethodNames(from: shufflePool, rng: &rng)
        for method in shufflePool where pickedNames.contains(method.name) {
            guard let params = makeShuffleOnlyParams(for: method, rng: &rng, usage: &usage) else { continue }
            let plan = KoParamTransformPlan(
                methodName: method.name,
                originalParams: method.params,
                params: params,
                mode: .augment,
                isStatic: method.isStatic,
                isPriorityBatch: false,
                unwrapStatements: [],
                wrappedSourceParams: []
            )
            guard plan.changed else { continue }
            appendPlan(plan, for: method, to: &plans)
        }
    }

    /// shuffle 候选：未包装、非 Impl 伴生、无 inout、常规参数≥2（closure 固定末尾，不参与打乱）。
    private func isShuffleEligible(
        _ method: KoCollectedMethod,
        among all: [KoCollectedMethod]
    ) -> Bool {
        guard !Self.isAlreadyWrapped(method) else { return false }
        guard !Self.isWrapImplCompanion(method, among: all) else { return false }
        guard !method.params.contains(where: \.isInout) else { return false }
        return Self.regularParamCount(method) >= 2
    }

    /// shuffle 阶段：从可打乱池随机抽一批（至少 `minShufflePerRun`，不超过 `maxSelectPercent`）。
    private func pickShuffleMethodNames(
        from shufflePool: [KoCollectedMethod],
        rng: inout KoSeededRNG
    ) -> Set<String> {
        guard !shufflePool.isEmpty else { return [] }
        let batchCfg = config.shuffleBatch
        let minCount = max(1, min(batchCfg.minShufflePerRun, shufflePool.count))
        let maxByPercent = max(
            minCount,
            shufflePool.count * batchCfg.maxSelectPercent / 100
        )
        let maxCount = min(shufflePool.count, maxByPercent)
        let span = max(0, maxCount - minCount)
        let target = minCount + (span > 0 ? rng.nextInt(upperBound: span + 1) : 0)
        return Set(rng.shuffled(shufflePool).prefix(target).map(\.name))
    }

    private func buildFullPhasePlans(
        from eligible: [KoCollectedMethod],
        rng: inout KoSeededRNG,
        usage: inout KoParamUseTemplateUsage,
        plans: inout [String: KoParamTransformPlan]
    ) {
        let batchNames = pickPriorityBatchMethodNames(from: eligible, rng: &rng)
        let batchMethods = eligible.filter { batchNames.contains($0.name) }
        let batchStrategies = assignBatchStrategies(methods: batchMethods, rng: &rng)

        for method in batchMethods {
            let strategy = batchStrategies[method.name] ?? .unchanged
            guard let plan = makePriorityBatchPlan(
                for: method,
                strategy: strategy,
                rng: &rng,
                usage: &usage
            ), plan.changed else { continue }
            appendPlan(plan, for: method, to: &plans)
        }

        for method in eligible where !batchNames.contains(method.name) {
            guard KoParamEligibility.canAugment(method) else { continue }
            guard !Self.isAlreadyWrapped(method) else { continue }
            guard let params = makeShuffleAugmentParams(for: method, rng: &rng, usage: &usage) else { continue }
            let plan = KoParamTransformPlan(
                methodName: method.name,
                originalParams: method.params,
                params: params,
                mode: .augment,
                isStatic: method.isStatic,
                isPriorityBatch: false,
                unwrapStatements: [],
                wrappedSourceParams: []
            )
            guard plan.changed else { continue }
            appendPlan(plan, for: method, to: &plans)
        }
    }

    /// 已做参数包装（首参 bundle 容器）的方法不再增参/打乱。
    private static func isAlreadyWrapped(_ method: KoCollectedMethod) -> Bool {
        method.params.contains { KoParamWrapPlanner.isWrappedBundleParameter($0) }
    }

    /// 包装后保留的 `ko_*Impl` 实现体，增参/打乱只动 public 签名。
    private static func isWrapImplCompanion(_ method: KoCollectedMethod, among all: [KoCollectedMethod]) -> Bool {
        guard method.name.hasSuffix("Impl") else { return false }
        let publicName = String(method.name.dropLast(4))
        guard publicName.hasPrefix("ko_") else { return false }
        return all.contains { $0.name == publicName && isAlreadyWrapped($0) }
    }

    private func appendPlan(_ plan: KoParamTransformPlan, for method: KoCollectedMethod, to plans: inout [String: KoParamTransformPlan]) {
        var resolved = plan.withRecordedArgumentMapping()
        if resolved.isStatic != method.isStatic {
            resolved = KoParamTransformPlan(
                methodName: plan.methodName,
                originalParams: plan.originalParams,
                params: plan.params,
                mode: plan.mode,
                isStatic: method.isStatic,
                isPriorityBatch: plan.isPriorityBatch,
                unwrapStatements: plan.unwrapStatements,
                wrappedSourceParams: plan.wrappedSourceParams,
                argumentMapping: resolved.argumentMapping
            )
        }
        let key = planKey(method)
        plans[key] = resolved
    }

    private func planKey(_ method: KoCollectedMethod) -> String {
        "\(method.file)|\(method.name)|\(method.isStatic ? "s" : "i")"
    }

    private func groupPlansByName(_ plans: [String: KoParamTransformPlan]) -> [String: [KoParamTransformPlan]] {
        var grouped: [String: [KoParamTransformPlan]] = [:]
        for plan in plans.values {
            grouped[plan.methodName, default: []].append(plan)
        }
        return grouped
    }

    /// regroup 已生成「public 增参 + 调 Impl」包装时，params 不再二次增参（调用点由 regroup 改为调 public）。
    private static func regroupSyntheticWrappedMethodNames(from methods: [KoCollectedMethod]) -> Set<String> {
        var result = Set<String>()
        let byFile = Dictionary(grouping: methods, by: \.file)
        for fileMethods in byFile.values {
            let byName = Dictionary(grouping: fileMethods, by: \.name)
            for name in byName.keys where !name.hasSuffix("Impl") {
                guard let implName = KoRegroupMethodPairing.implCompanionName(for: name),
                      let implMethods = byName[implName], !implMethods.isEmpty,
                      let publicMethods = byName[name], !publicMethods.isEmpty
                else { continue }
                let implRegular = implMethods.map(regularParamCount).min() ?? 0
                let maxPublic = publicMethods.map(regularParamCount).max() ?? 0
                if maxPublic > implRegular {
                    result.insert(name)
                }
            }
        }
        return result
    }

    private static func regularParamCount(_ method: KoCollectedMethod) -> Int {
        method.params.filter { !$0.isClosure }.count
    }

    // MARK: - Priority batch（不变 / 仅增参 / 包装；不参与后续打乱与增参）

    private func pickPriorityBatchMethodNames(
        from eligible: [KoCollectedMethod],
        rng: inout KoSeededRNG
    ) -> Set<String> {
        let batchCfg = config.priorityBatch
        let wrapPool = eligible.filter(KoParamEligibility.canWrap)
        var picked = Array(rng.shuffled(wrapPool).prefix(min(batchCfg.minWrapPerRun, wrapPool.count)))
        let pickedNames = Set(picked.map(\.name))
        let remaining = eligible.filter { !pickedNames.contains($0.name) }

        let minCount = max(1, eligible.count * batchCfg.minSelectPercent / 100)
        let maxCount = max(
            minCount,
            min(eligible.count, eligible.count * batchCfg.maxSelectPercent / 100)
        )
        var targetCount = minCount + rng.nextInt(upperBound: maxCount - minCount + 1)
        targetCount = max(targetCount, picked.count)
        let need = targetCount - picked.count
        if need > 0 {
            picked.append(contentsOf: rng.shuffled(remaining).prefix(need))
        }
        return Set(picked.map(\.name))
    }

    private func assignBatchStrategies(
        methods: [KoCollectedMethod],
        rng: inout KoSeededRNG
    ) -> [String: KoParamTransformStrategy] {
        let batchCfg = config.priorityBatch
        var result: [String: KoParamTransformStrategy] = [:]
        let wrapEligible = methods.filter(KoParamEligibility.canWrap)
        let reserveCount = min(batchCfg.minWrapPerRun, wrapEligible.count)
        for method in rng.shuffled(wrapEligible).prefix(reserveCount) {
            result[method.name] = .wrap
        }
        for method in methods where result[method.name] == nil {
            var pool: [KoParamTransformStrategy] = [.unchanged]
            if KoParamEligibility.canAugment(method) { pool.append(.augment) }
            if KoParamEligibility.canWrap(method) { pool.append(.wrap) }
            result[method.name] = pool[rng.nextInt(upperBound: pool.count)]
        }
        return result
    }

    private func makePriorityBatchPlan(
        for method: KoCollectedMethod,
        strategy: KoParamTransformStrategy,
        rng: inout KoSeededRNG,
        usage: inout KoParamUseTemplateUsage
    ) -> KoParamTransformPlan? {
        switch strategy {
        case .unchanged:
            return nil
        case .augment:
            guard let params = makeBatchAugmentParams(for: method, rng: &rng, usage: &usage) else { return nil }
            return KoParamTransformPlan(
                methodName: method.name,
                originalParams: method.params,
                params: params,
                mode: .augment,
                isStatic: method.isStatic,
                isPriorityBatch: true,
                unwrapStatements: [],
                wrappedSourceParams: []
            )
        case .wrap:
            return makeWrapPlan(for: method, rng: &rng)
        }
    }

    /// 优先批次的「增参」：可新增 synthetic + 模板，但不打乱已有参数顺序。
    private func makeBatchAugmentParams(
        for method: KoCollectedMethod,
        rng: inout KoSeededRNG,
        usage: inout KoParamUseTemplateUsage,
        minimumSynthetic: Int = 0
    ) -> [KoParamSpec]? {
        let regular = method.params.filter { !$0.isClosure }
        let closureParams = method.params.filter(\.isClosure)
        let forbidden = method.localNames

        var working = regular

        let room = KoParamSyntheticBuilder.syntheticRoom(
            for: method.params,
            maxTotalParams: config.maxSyntheticParamCountPerMethod
        )
        let addCount = KoParamSyntheticBuilder.pickAddCount(
            room: room,
            minimum: minimumSynthetic,
            cap: room,
            rng: &rng
        )
        if addCount > 0 {
            let synthetic = KoParamSyntheticBuilder.makeSyntheticParams(
                count: addCount,
                existingParams: method.params,
                localNames: forbidden,
                rng: &rng
            )
            working = KoParamSyntheticBuilder.insertSynthetic(synthetic, into: working, rng: &rng)
        } else if minimumSynthetic > 0 {
            return nil
        }

        // augment 仅增参：不 normalize 已有无 label 形参，避免 `_ vc` 被随机加 label 导致调用点 sync 失败。
        var result = working + closureParams
        var uniqueLabels = externalLabelSet(of: closureParams)
        result = ensureUniqueLabels(result, usedLabels: &uniqueLabels, forbidden: forbidden, rng: &rng)
        KoParamUseTemplateLoader.assignOneSyntheticUse(
            methodName: method.name,
            params: &result,
            usage: &usage,
            insertProbabilityPercent: config.paramUse.insertProbabilityPercent,
            rng: &rng
        )
        guard result.contains(where: \.isSynthetic) || minimumSynthetic == 0 else { return nil }
        return result
    }

    private func makeWrapPlan(for method: KoCollectedMethod, rng: inout KoSeededRNG) -> KoParamTransformPlan? {
        let regular = method.params.filter { !$0.isClosure }
        let closures = method.params.filter(\.isClosure)
        var forbidden = method.localNames
        forbidden.formUnion(regular.map(\.name))
        forbidden.formUnion(regular.map(\.label).filter { $0 != "_" })
        guard let wrap = KoParamWrapPlanner.build(
            regularParams: regular,
            closureParams: closures,
            forbiddenNames: forbidden,
            rng: &rng
        ) else { return nil }

        return KoParamTransformPlan(
            methodName: method.name,
            originalParams: method.params,
            params: wrap.publicParams,
            mode: .wrap(wrap.kind),
            isStatic: method.isStatic,
            isPriorityBatch: true,
            unwrapStatements: wrap.unwrapStatements,
            wrappedSourceParams: wrap.sourceParams
        )
    }

    /// 仅增参 + 模板，不打乱已有参数顺序、不重命名 label。
    private func makeAugmentOnlyParams(
        for method: KoCollectedMethod,
        rng: inout KoSeededRNG,
        usage: inout KoParamUseTemplateUsage
    ) -> [KoParamSpec]? {
        makeBatchAugmentParams(for: method, rng: &rng, usage: &usage, minimumSynthetic: 1)
    }

    /// 仅重命名外部 label / 内部名规范化，不打乱顺序、不增参。
    private func makeRenameOnlyParams(
        for method: KoCollectedMethod,
        rng: inout KoSeededRNG
    ) -> [KoParamSpec]? {
        let regular = method.params.filter { !$0.isClosure }
        let closureParams = method.params.filter(\.isClosure)
        guard !regular.isEmpty else { return nil }
        let forbidden = method.localNames

        var usedLabels = externalLabelSet(of: regular + closureParams)
        var working = relabelExisting(regular, usedLabels: &usedLabels, forbidden: forbidden, rng: &rng)
        var result = normalizeUnlabeled(working + closureParams, usedLabels: &usedLabels, forbidden: forbidden, rng: &rng)
        var uniqueLabels = usedLabels
        result = ensureUniqueLabels(result, usedLabels: &uniqueLabels, forbidden: forbidden, rng: &rng)
        guard fingerprintLike(method.params) != fingerprintLike(result) else { return nil }
        return result
    }

    /// 仅打乱常规参数顺序，不重命名 label、不新增 synthetic；closure 固定末尾。
    private func makeShuffleOnlyParams(
        for method: KoCollectedMethod,
        rng: inout KoSeededRNG,
        usage: inout KoParamUseTemplateUsage
    ) -> [KoParamSpec]? {
        _ = usage
        let regular = method.params.filter { !$0.isClosure }
        let closureParams = method.params.filter(\.isClosure)
        guard regular.count >= 2 else { return nil }

        var working = regular
        if rng.chance(70) {
            working = rng.shuffled(working)
        }
        let result = working + closureParams
        guard fingerprintLike(method.params) != fingerprintLike(result) else { return nil }
        return result
    }

    private func fingerprintLike(_ params: [KoParamSpec]) -> String {
        params.map {
            "\($0.label)|\($0.name)|\($0.typeText)|\($0.isSynthetic)"
        }.joined(separator: ";")
    }

    // MARK: - 其余有参方法：打乱顺序 + 增参 + 模板

    private func makeShuffleAugmentParams(
        for method: KoCollectedMethod,
        rng: inout KoSeededRNG,
        usage: inout KoParamUseTemplateUsage
    ) -> [KoParamSpec]? {
        let regular = method.params.filter { !$0.isClosure }
        let closureParams = method.params.filter(\.isClosure)
        let forbidden = method.localNames

        var usedLabels = externalLabelSet(of: regular + closureParams)

        var working = relabelExisting(regular, usedLabels: &usedLabels, forbidden: forbidden, rng: &rng)

        if working.count >= 2, rng.chance(70) {
            working = rng.shuffled(working)
        }

        let totalCount = working.count + closureParams.count
        if totalCount < config.maxSyntheticParamCountPerMethod {
            let room = config.maxSyntheticParamCountPerMethod - totalCount
            let addCount = KoParamSyntheticBuilder.pickAddCount(room: room, minimum: 0, cap: room, rng: &rng)
            if addCount > 0 {
                let synthetic = KoParamSyntheticBuilder.makeSyntheticParams(
                    count: addCount,
                    existingParams: method.params,
                    localNames: forbidden,
                    rng: &rng
                )
                working = KoParamSyntheticBuilder.insertSynthetic(synthetic, into: working, rng: &rng)
            }
        }

        var result = normalizeUnlabeled(working + closureParams, usedLabels: &usedLabels, forbidden: forbidden, rng: &rng)
        var uniqueLabels = usedLabels
        result = ensureUniqueLabels(result, usedLabels: &uniqueLabels, forbidden: forbidden, rng: &rng)
        KoParamUseTemplateLoader.assignOneSyntheticUse(
            methodName: method.name,
            params: &result,
            usage: &usage,
            insertProbabilityPercent: config.paramUse.insertProbabilityPercent,
            rng: &rng
        )
        return result
    }

    private func ensureUniqueLabels(
        _ params: [KoParamSpec],
        usedLabels: inout Set<String>,
        forbidden: Set<String>,
        rng: inout KoSeededRNG
    ) -> [KoParamSpec] {
        params.map { param in
            guard !param.isUnlabeled, param.label != "_" else { return param }
            var label = param.label
            if usedLabels.contains(label) {
                label = KoParamNamePool.pickLabel(used: &usedLabels, forbidden: forbidden, rng: &rng)
            }
            usedLabels.insert(label)
            guard label != param.label else { return param }
            return KoParamSpec(
                label: label,
                name: param.name,
                typeText: param.typeText,
                defaultValue: param.defaultValue,
                isSynthetic: param.isSynthetic,
                isClosure: param.isClosure,
                isInout: param.isInout,
                useStatements: param.useStatements
            )
        }
    }

    private func normalizeUnlabeled(
        _ params: [KoParamSpec],
        usedLabels: inout Set<String>,
        forbidden: Set<String>,
        rng: inout KoSeededRNG
    ) -> [KoParamSpec] {
        let nonClosureIndices = params.indices.filter { !params[$0].isClosure }
        let unlabeledIndices = nonClosureIndices.filter { params[$0].isUnlabeled }
        guard unlabeledIndices.count > 1 else { return params }

        var result = params
        for index in unlabeledIndices.dropLast() {
            let param = result[index]
            if !param.isUnlabeled { continue }
            let label = KoParamNamePool.pickLabel(used: &usedLabels, forbidden: forbidden, rng: &rng)
            result[index] = KoParamSpec(
                label: label,
                name: param.name,
                typeText: param.typeText,
                defaultValue: param.defaultValue,
                isSynthetic: param.isSynthetic,
                isClosure: param.isClosure,
                isInout: param.isInout,
                useStatements: param.useStatements
            )
        }
        return result
    }

    private func relabelExisting(
        _ params: [KoParamSpec],
        usedLabels: inout Set<String>,
        forbidden: Set<String>,
        rng: inout KoSeededRNG
    ) -> [KoParamSpec] {
        guard !params.isEmpty else { return params }

        return params.map { param in
            guard rng.chance(65) else { return param }

            if !param.isUnlabeled {
                usedLabels.remove(param.label)
            }

            let newLabel = KoParamNamePool.pickLabel(used: &usedLabels, forbidden: forbidden, rng: &rng)
            return KoParamSpec(
                label: newLabel,
                name: param.name,
                typeText: param.typeText,
                defaultValue: param.defaultValue,
                isSynthetic: false,
                isClosure: false,
                isInout: param.isInout,
                useStatements: []
            )
        }
    }

    /// 已占用的外部 label（含 trailing closure 形参），避免 `retry` 等与闭包 label 冲突。
    private func externalLabelSet(of params: [KoParamSpec]) -> Set<String> {
        Set(
            params.compactMap { param in
                guard !param.isUnlabeled, param.label != "_" else { return nil }
                return param.label
            }
        )
    }
}
