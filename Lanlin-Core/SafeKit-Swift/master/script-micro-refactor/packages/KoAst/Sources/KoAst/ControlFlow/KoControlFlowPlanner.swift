import Foundation

struct KoControlFlowPlanner {
    let config: KoControlFlowTransformConfig
    var rng: KoSeededRNG

    init(seed: UInt64, config: KoControlFlowTransformConfig = KoAstConfig.shared.transformControlFlow) {
        self.config = config
        self.rng = KoSeededRNG(seed: seed)
    }

    mutating func buildPlans(from sites: [KoControlFlowSite]) -> KoControlFlowPlanResult {
        let eligible = sites.filter { KoControlFlowEligibility.isEligibleSite($0, config: config) }
        guard !eligible.isEmpty else {
            return KoControlFlowPlanResult(eligibleCount: 0, targetCount: 0, plans: [], skippedOverlap: 0, skippedInvalid: 0)
        }

        let minCount = max(1, eligible.count * config.minSelectPercent / 100)
        let maxCount = max(
            minCount,
            min(eligible.count, eligible.count * config.maxSelectPercent / 100)
        )
        let targetCount = minCount + rng.nextInt(upperBound: maxCount - minCount + 1)

        let shuffled = rng.shuffled(eligible)
        var plans: [KoControlFlowPlan] = []
        var perMethod: [String: Int] = [:]
        var flagIndex = 0
        var skippedOverlap = 0
        var skippedInvalid = 0

        for site in shuffled {
            if plans.count >= targetCount { break }
            let count = perMethod[site.methodName, default: 0]
            if count >= config.maxPerMethod { continue }

            guard let pattern = KoControlFlowPatternRegistry.pickPattern(
                for: site,
                config: config,
                rng: &rng,
                usedFamilies: plans.map(\.patternID.family),
                switchDispatchCount: plans.filter(\.patternID.usesSwitchDispatch).count,
                plannedCount: plans.count
            )
            else { continue }

            if plans.contains(where: { overlapsForPlanning(existing: $0, newSite: site, newPattern: pattern) }) {
                skippedOverlap += 1
                continue
            }

            let sentinelCount = KoControlFlowPatternApply.sentinelCount(pattern: pattern, site: site)
            let sentinels = KoControlFlowPatternRegistry.pickSentinels(
                count: sentinelCount,
                config: config,
                rng: &rng
            )
            let carrierKind = KoControlFlowCarrierRegistry.pick(for: pattern, site: site, rng: &rng)
            let flagName = KoControlFlowPatternRegistry.makeFlagName(index: flagIndex, rng: &rng)
            flagIndex += 1

            let plan = KoControlFlowPlan(
                site: site,
                patternID: pattern,
                flagName: flagName,
                sentinels: sentinels,
                carrierKind: carrierKind
            )

            guard KoControlFlowPatternApply.rewrite(plan: plan) != nil else {
                skippedInvalid += 1
                continue
            }

            plans.append(plan)
            perMethod[site.methodName] = count + 1
        }

        return KoControlFlowPlanResult(
            eligibleCount: eligible.count,
            targetCount: targetCount,
            plans: plans,
            skippedOverlap: skippedOverlap,
            skippedInvalid: skippedInvalid
        )
    }

    /// GD02/GD04 改写会吞掉 guard tail；tail 内的站点若再单独改写会导致 UTF-8 贴片错位。
    private func overlapsForPlanning(
        existing: KoControlFlowPlan,
        newSite: KoControlFlowSite,
        newPattern: KoControlFlowPatternID
    ) -> Bool {
        if existing.site.overlaps(newSite) { return true }
        if guardTailContains(existing.site, offset: newSite.utf8Offset) { return true }
        if guardTailContains(newSite, offset: existing.site.utf8Offset) { return true }
        if consumesGuardTail(pattern: existing.patternID, site: existing.site),
           existing.site.utf8Range.contains(newSite.utf8Offset) {
            return true
        }
        if consumesGuardTail(pattern: newPattern, site: newSite),
           newSite.utf8Range.contains(existing.site.utf8Offset) {
            return true
        }
        return false
    }

    private func guardTailContains(_ site: KoControlFlowSite, offset: Int) -> Bool {
        guard case .guardStmt(_, let tail, _) = site.construct, !tail.isEmpty else { return false }
        return site.utf8Range.contains(offset) && offset > site.utf8Offset
    }

    private func consumesGuardTail(pattern: KoControlFlowPatternID, site: KoControlFlowSite) -> Bool {
        guard case .guardStmt(_, let tail, _) = site.construct, !tail.isEmpty else { return false }
        return pattern == .gd02 || pattern == .gd04
    }
}
