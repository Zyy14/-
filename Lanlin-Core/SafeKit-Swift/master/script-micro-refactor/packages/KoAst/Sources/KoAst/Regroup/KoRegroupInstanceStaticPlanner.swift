import Foundation

enum KoRegroupInstanceStaticPlanner {
    static func plan(directory: URL, seed: UInt64) -> KoRegroupInstanceStaticPlanResult {
        let batch = KoAstConfig.shared.transformRegroup.instanceStatic
        let (candidates, holderPropertyTypes, kernelHostProperties, nestedHolderLinks) =
            KoRegroupInstanceStaticAnalyzer.analyze(directory: directory)

        var rng = KoSeededRNG(seed: seed)
        let minP = min(batch.minSelectPercent, batch.maxSelectPercent)
        let maxP = max(batch.minSelectPercent, batch.maxSelectPercent)
        let selectPercent = minP == maxP ? minP : minP + rng.nextInt(upperBound: maxP - minP + 1)

        let pickCount: Int = {
            guard !candidates.isEmpty else { return 0 }
            let raw = candidates.count * selectPercent / 100
            return min(candidates.count, max(1, raw))
        }()

        let picked = Array(
            rng.shuffled(candidates)
                .prefix(pickCount)
        )

        return KoRegroupInstanceStaticPlanResult(
            plan: KoRegroupInstanceStaticPlan(entries: Set(picked)),
            picked: picked,
            eligibleCount: candidates.count,
            selectPercent: selectPercent,
            holderPropertyTypes: holderPropertyTypes,
            kernelHostProperties: kernelHostProperties,
            nestedHolderLinks: nestedHolderLinks
        )
    }
}
