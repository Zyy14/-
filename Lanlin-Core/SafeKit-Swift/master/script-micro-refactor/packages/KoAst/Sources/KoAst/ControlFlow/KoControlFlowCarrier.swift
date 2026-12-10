import Foundation

/// 改写产物中的 flag / state 载体类型（随机选取，避免全是 String）。
enum KoControlFlowCarrierKind: String, CaseIterable, Equatable {
    case string
    case int
    case bool
    case stringArray
    case stringSet
    case stringDictionary
}

enum KoControlFlowCarrierRegistry {
    static func pick(
        for pattern: KoControlFlowPatternID,
        site: KoControlFlowSite,
        rng: inout KoSeededRNG
    ) -> KoControlFlowCarrierKind {
        let options = eligible(for: pattern, site: site)
        return options[rng.nextInt(upperBound: options.count)]
    }

    static func eligible(
        for pattern: KoControlFlowPatternID,
        site: KoControlFlowSite
    ) -> [KoControlFlowCarrierKind] {
        var kinds: [KoControlFlowCarrierKind]
        switch pattern {
        case .fs04, .fs14, .fs11, .fs15:
            kinds = [.int]
        case .fs05, .fs18:
            kinds = [.string]
        case .fs06:
            kinds = [.stringArray]
        case .fs08, .fs16:
            kinds = [.int]
        case .fs03:
            kinds = [.string, .int]
        case .fs10:
            kinds = [.string]
        case .gd04:
            kinds = [.string]
        default:
            if pattern.usesSwitchDispatch {
                if site.branches.count <= 2 {
                    kinds = [.string, .int, .bool]
                } else {
                    kinds = [.string, .int]
                }
            } else {
                kinds = [.string, .int, .bool, .stringArray, .stringSet, .stringDictionary]
            }
        }
        if !allowsBoolCarrier(pattern: pattern, site: site) {
            kinds.removeAll { $0 == .bool }
        }
        if kinds.isEmpty { kinds = [.string] }
        return kinds
    }

    /// bool 只能可靠表达二态；多分支配发无法区分各分支。
    private static func allowsBoolCarrier(
        pattern: KoControlFlowPatternID,
        site: KoControlFlowSite
    ) -> Bool {
        switch pattern {
        case .gd01, .gd03:
            return true
        default:
            return site.branches.count <= 1
        }
    }
}

/// 按载体类型生成声明、赋值与分支比较表达式。
struct KoControlFlowCarrierEmitter {
    let kind: KoControlFlowCarrierKind
    let name: String

    func intCode(at index: Int) -> Int {
        index + 1
    }

    func declareVar(useLet: Bool = false) -> String {
        switch kind {
        case .string:
            if useLet { return "let \(name): String" }
            return "var \(name) = \"\""
        case .int:
            return "var \(name): Int = 0"
        case .bool:
            return "var \(name) = false"
        case .stringArray:
            return "var \(name): [String] = []"
        case .stringSet:
            return "var \(name): Set<String> = []"
        case .stringDictionary:
            return "var \(name): [String: Bool] = [:]"
        }
    }

    func declareOptionalVar() -> String {
        "var \(name): String?"
    }

    func activateAssign(sentinel: String, at index: Int) -> String {
        switch kind {
        case .string:
            return "\(name) = \"\(sentinel)\""
        case .int:
            return "\(name) = \(intCode(at: index))"
        case .bool:
            return "\(name) = true"
        case .stringArray:
            return "\(name).append(\"\(sentinel)\")"
        case .stringSet:
            return "\(name).insert(\"\(sentinel)\")"
        case .stringDictionary:
            return "\(name)[\"\(sentinel)\"] = true"
        }
    }

    func deactivateAssign(sentinel: String, at index: Int) -> String {
        switch kind {
        case .string:
            return "\(name) = \"\(sentinel)\""
        case .int:
            return "\(name) = \(intCode(at: index))"
        case .bool:
            return "\(name) = false"
        case .stringArray:
            return "\(name).removeAll()"
        case .stringSet:
            return "\(name).removeAll()"
        case .stringDictionary:
            return "\(name).removeAll()"
        }
    }

    func switchCaseLabel(sentinel: String, at index: Int) -> String {
        switch kind {
        case .string:
            return "\"\(sentinel)\""
        case .int:
            return "\(intCode(at: index))"
        case .bool:
            return "true"
        case .stringArray, .stringSet, .stringDictionary:
            return "\"\(sentinel)\""
        }
    }

    func dispatchIfCondition(sentinel: String, at index: Int) -> String {
        switch kind {
        case .string:
            return "\(name) == \"\(sentinel)\""
        case .int:
            return "\(name) == \(intCode(at: index))"
        case .bool:
            return "\(name)"
        case .stringArray:
            return "\(name).contains(\"\(sentinel)\")"
        case .stringSet:
            return "\(name).contains(\"\(sentinel)\")"
        case .stringDictionary:
            return "\(name)[\"\(sentinel)\"] == true"
        }
    }

    var forLoopItemName: String { "_cf_item" }

    func forLoopSwitchSubject() -> String {
        forLoopItemName
    }
}

extension KoControlFlowPlan {
    var carrier: KoControlFlowCarrierEmitter {
        KoControlFlowCarrierEmitter(kind: carrierKind, name: flagName)
    }
}
