import Foundation

/// 将搬迁单元分配到多个 KoR* 类：目标方法数近似正态，避免过多「极大/极小」类。
enum KoRegroupBucketAllocator {
    static func assign(
        units: [[KoRegroupExtractedMethod]],
        bucketCount: Int,
        rng: inout KoSeededRNG
    ) -> [[KoRegroupExtractedMethod]] {
        guard bucketCount > 0 else { return [] }
        let shuffled = rng.shuffled(units)
        guard !shuffled.isEmpty else {
            return Array(repeating: [], count: bucketCount)
        }
        if bucketCount == 1 {
            return [shuffled.flatMap { $0 }]
        }

        let totalMethods = shuffled.reduce(0) { $0 + $1.count }
        let targets = normalLikeMethodTargets(
            bucketCount: bucketCount,
            totalMethods: totalMethods,
            rng: &rng
        )
        var buckets = Array(repeating: [KoRegroupExtractedMethod](), count: bucketCount)
        var current = Array(repeating: 0, count: bucketCount)

        for unit in shuffled {
            let idx = pickBucket(targets: targets, current: current, rng: &rng)
            buckets[idx].append(contentsOf: unit)
            current[idx] += unit.count
        }
        return buckets
    }

    /// 整数目标：和为 `totalMethods`，每桶至少 1（在可分配时），权重近似 N(μ, σ²)。
    static func normalLikeMethodTargets(
        bucketCount: Int,
        totalMethods: Int,
        rng: inout KoSeededRNG
    ) -> [Int] {
        guard bucketCount > 0 else { return [] }
        if totalMethods <= bucketCount {
            var targets = Array(repeating: 0, count: bucketCount)
            for i in 0..<totalMethods {
                targets[i] = 1
            }
            return targets
        }

        let minEach = minimumMethodsPerBucket(totalMethods: totalMethods, bucketCount: bucketCount)
        let residual = totalMethods - bucketCount * minEach
        let weights = (0..<bucketCount).map { _ in bellWeight(rng: &rng) }
        let extras = distributeByLargestRemainder(total: residual, weights: weights)
        return extras.map { minEach + $0 }
    }

    /// 方法够分时抬高下限，减少「仅 1 个方法」的类。
    private static func minimumMethodsPerBucket(totalMethods: Int, bucketCount: Int) -> Int {
        if totalMethods >= bucketCount * 4 { return 3 }
        if totalMethods >= bucketCount * 2 { return 2 }
        return 1
    }

    private static func bellWeight(rng: inout KoSeededRNG) -> Double {
        var sum = 0.0
        for _ in 0..<8 {
            sum += Double(rng.nextInt(upperBound: 10_000)) / 10_000.0
        }
        // Irwin-Hall(8) ∈ [0,1]；平移缩放使均值≈1、尾部较窄
        return 0.35 + 1.3 * (sum / 8.0)
    }

    private static func distributeByLargestRemainder(total: Int, weights: [Double]) -> [Int] {
        guard total > 0, !weights.isEmpty else {
            return Array(repeating: 0, count: weights.count)
        }
        let weightSum = weights.reduce(0, +)
        guard weightSum > 0 else {
            let base = total / weights.count
            var result = Array(repeating: base, count: weights.count)
            for i in 0..<(total % weights.count) {
                result[i] += 1
            }
            return result
        }

        let ideals = weights.map { Double(total) * $0 / weightSum }
        var floors = ideals.map { Int($0.rounded(.down)) }
        var assigned = floors.reduce(0, +)
        let remainders = zip(ideals, floors).map { $0.0 - Double($0.1) }
        let order = remainders.indices.sorted { remainders[$0] > remainders[$1] }
        var cursor = 0
        while assigned < total {
            floors[order[cursor]] += 1
            assigned += 1
            cursor += 1
            if cursor >= order.count { cursor = 0 }
        }
        while assigned > total {
            if let idx = order.first(where: { floors[$0] > 0 }) {
                floors[idx] -= 1
                assigned -= 1
            } else {
                break
            }
        }
        return floors
    }

    private static func pickBucket(
        targets: [Int],
        current: [Int],
        rng: inout KoSeededRNG
    ) -> Int {
        var best: [Int] = []
        var bestScore = Int.min
        for i in targets.indices {
            let score = targets[i] - current[i]
            if score > bestScore {
                bestScore = score
                best = [i]
            } else if score == bestScore {
                best.append(i)
            }
        }
        return best[rng.nextInt(upperBound: best.count)]
    }
}
