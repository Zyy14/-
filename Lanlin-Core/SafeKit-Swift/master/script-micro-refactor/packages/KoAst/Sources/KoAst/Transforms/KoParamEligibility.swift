import Foundation

enum KoParamTransformStrategy: Equatable {
    case unchanged
    case augment
    case wrap
}

enum KoParamEligibility {
    /// 含 inout 参数的方法不参与增参/包装（调用改写不安全）。
    static func canAugment(_ method: KoCollectedMethod) -> Bool {
        !method.params.contains(where: \.isInout)
    }

    /// 包装：至少 2 个常规参数、无 closure/inout、类型均为可包装标量。
    static func canWrap(_ method: KoCollectedMethod) -> Bool {
        if method.params.contains(where: { $0.isClosure || $0.isInout }) { return false }
        let regular = method.params.filter { !$0.isClosure }
        guard regular.count >= 2 else { return false }
        return regular.allSatisfy { isSimpleWrappableType($0.typeText) }
    }

    static func pickStrategy(for method: KoCollectedMethod, rng: inout KoSeededRNG) -> KoParamTransformStrategy {
        var pool: [KoParamTransformStrategy] = [.unchanged]
        if canAugment(method) { pool.append(.augment) }
        if canWrap(method) { pool.append(.wrap) }
        return pool[rng.nextInt(upperBound: pool.count)]
    }

    static func isSimpleWrappableType(_ typeText: String) -> Bool {
        var t = typeText.trimmingCharacters(in: .whitespacesAndNewlines)
        if t.hasPrefix("inout ") { return false }
        if t.contains("->") { return false }
        if t.contains("@") { return false }
        if t.contains("any ") || t == "Any" { return false }
        if t.contains("<") || t.contains("[") || t.contains("]") || t.contains(":") {
            return false
        }
        if t.hasSuffix("?") {
            t = String(t.dropLast())
        }
        let allowed: Set<String> = [
            "Int", "UInt", "Int32", "Int64", "Bool", "String",
            "Double", "Float", "CGFloat",
        ]
        return allowed.contains(t)
    }
}
