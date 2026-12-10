import Foundation

enum KoControlFlowPatternFamily: String, CaseIterable {
    case flagSwitch = "flag_switch"
    case pipeStage = "pipe_stage"
    case multiBranch = "multi_branch"
    case deferSwitch = "defer_iife"
    case optionalArray = "optional_array"
    case tupleSwitch = "tuple_switch"
    case guardIndirect = "guard_indirect"
    case switchIndirect = "switch_indirect"
    /// 非 switch：if / else-if 比较 flag 分发
    case ifDispatch = "if_dispatch"
    /// 非 switch：guard / 纯 if-else 分发
    case guardDispatch = "guard_dispatch"
    /// 非 switch：defer + if
    case deferIf = "defer_if"
    /// 非 switch：位掩码 + if 测试
    case bitIf = "bit_if"
    /// 非 switch：Optional + if let 比较
    case optionalIf = "optional_if"
}

enum KoControlFlowPatternID: String, CaseIterable {
    case fs01 = "FS01"
    case fs02 = "FS02"
    case fs03 = "FS03"
    case fs04 = "FS04"
    case fs05 = "FS05"
    case fs06 = "FS06"
    case fs07 = "FS07"
    case fs08 = "FS08"
    case fs09 = "FS09"
    case fs10 = "FS10"
    case fs11 = "FS11"
    case fs12 = "FS12"
    case fs13 = "FS13"
    case fs14 = "FS14"
    case fs15 = "FS15"
    case fs16 = "FS16"
    case fs17 = "FS17"
    case fs18 = "FS18"
    case fs19 = "FS19"
    case gd01 = "GD01"
    case gd02 = "GD02"
    case gd03 = "GD03"
    case gd04 = "GD04"
    case sw01 = "SW01"
    case sw02 = "SW02"

    var family: KoControlFlowPatternFamily {
        switch self {
        case .fs01, .fs02, .fs04:
            return .flagSwitch
        case .fs03:
            return .flagSwitch
        case .fs05, .fs06:
            return .optionalArray
        case .fs07, .fs08, .fs09:
            return .multiBranch
        case .fs10:
            return .tupleSwitch
        case .fs11:
            return .pipeStage
        case .fs12:
            return .flagSwitch
        case .fs13, .fs14, .fs17:
            return .ifDispatch
        case .fs15:
            return .ifDispatch
        case .fs16:
            return .bitIf
        case .fs18:
            return .optionalIf
        case .fs19:
            return .ifDispatch
        case .gd01, .gd02:
            return .guardIndirect
        case .gd03, .gd04:
            return .guardDispatch
        case .sw01:
            return .switchIndirect
        case .sw02:
            return .ifDispatch
        }
    }

    /// 最终分支体是否经由 `switch` 分发（用于 planner 多样性约束）。
    var usesSwitchDispatch: Bool {
        switch self {
        case .fs13, .fs14, .fs15, .fs16, .fs17, .fs18, .fs19, .gd03, .gd04, .sw02:
            return false
        default:
            return true
        }
    }

    var label: String {
        switch self {
        case .fs01: return "var String + if assign + switch"
        case .fs02: return "let String + if/else sentinel + switch"
        case .fs03: return "String state + switch"
        case .fs04: return "Int code carrier + switch"
        case .fs05: return "Optional String + if let + inner switch"
        case .fs06: return "[String] pending + for switch"
        case .fs07: return "else-if chain → key + switch"
        case .fs08: return "UInt8 bitmask + switch"
        case .fs09: return "path string encoding + switch"
        case .fs10: return "(tier1,tier2) tuple switch"
        case .fs11: return "pipe Int stage + switch"
        case .fs12: return "switch dispatch (FS01 variant)"
        case .fs13: return "var String + if assign + if/else-if compare"
        case .fs14: return "Int code + if compare dispatch"
        case .fs15: return "Int state + if compare"
        case .fs16: return "UInt8 bitmask + if bit-test chain"
        case .fs17: return "path key + if/else-if compare dispatch"
        case .fs18: return "Optional String + if let compare"
        case .fs19: return "if compare dispatch (FS13 variant)"
        case .gd01: return "bool guard → flag + switch (tail outside)"
        case .gd02: return "guard binding → if-let + flag switch (tail inside)"
        case .gd03: return "bool guard → flag + guard compare (tail outside)"
        case .gd04: return "guard binding / bool → plain if-else (tail inside)"
        case .sw01: return "switch → if/else-if key + switch"
        case .sw02: return "switch → if/else-if key + if compare dispatch"
        }
    }
}

enum KoControlFlowPatternRegistry {
    static func enabledPatterns(config: KoControlFlowTransformConfig) -> [KoControlFlowPatternID] {
        KoControlFlowPatternID.allCases.filter { config.enabledPatternIDs.contains($0.rawValue) }
    }

    static func pickPattern(
        for site: KoControlFlowSite,
        config: KoControlFlowTransformConfig,
        rng: inout KoSeededRNG,
        usedFamilies: [KoControlFlowPatternFamily] = [],
        switchDispatchCount: Int = 0,
        plannedCount: Int = 0
    ) -> KoControlFlowPatternID? {
        let eligible = enabledPatterns(config: config).filter {
            KoControlFlowEligibility.pattern($0, canApplyTo: site, config: config)
        }
        guard !eligible.isEmpty else { return nil }

        let switchRatio = plannedCount > 0 ? Double(switchDispatchCount) / Double(plannedCount) : 0

        var weighted: [(KoControlFlowPatternID, Int)] = []
        for pattern in eligible {
            var weight = config.familyWeights[pattern.family.rawValue] ?? 10
            if weight <= 0 { continue }

            let familyUseCount = usedFamilies.filter { $0 == pattern.family }.count
            if familyUseCount > 0 {
                weight = max(1, weight / (familyUseCount + 1))
            }

            if pattern.usesSwitchDispatch {
                if switchRatio >= 0.45 {
                    weight = max(1, weight / 4)
                }
            } else if switchRatio >= 0.35 {
                weight = weight * 2
            }

            weighted.append((pattern, weight))
        }
        guard !weighted.isEmpty else { return eligible[rng.nextInt(upperBound: eligible.count)] }

        let total = weighted.reduce(0) { $0 + $1.1 }
        var pick = rng.nextInt(upperBound: total)
        for (pattern, weight) in weighted {
            if pick < weight { return pattern }
            pick -= weight
        }
        return weighted.last?.0
    }

    static func pickSentinels(
        count: Int,
        config: KoControlFlowTransformConfig,
        rng: inout KoSeededRNG
    ) -> [String] {
        guard count > 0 else { return [] }
        var pool = config.sentinelPool.filter { KoControlFlowSafety.sentinelIsValid($0) }
        if pool.isEmpty {
            pool = KoControlFlowTransformConfig.fallback.sentinelPool
        }
        var used = Set<String>()
        var result: [String] = []
        for index in 0..<count {
            var attempts = 0
            while attempts < 32 {
                let base = pool[rng.nextInt(upperBound: pool.count)]
                let candidate = count == 1 ? base : "\(base)_\(index)"
                if !used.contains(candidate) {
                    used.insert(candidate)
                    result.append(candidate)
                    break
                }
                attempts += 1
            }
            if result.count <= index {
                result.append("s\(index)")
            }
        }
        return result
    }

    static func makeFlagName(index: Int, rng: inout KoSeededRNG) -> String {
        let stems = ["_cf_route", "_cf_flag", "_cf_key", "_cf_code", "_cf_tag", "_cf_stage"]
        let stem = stems[rng.nextInt(upperBound: stems.count)]
        return "\(stem)\(index)"
    }
}
