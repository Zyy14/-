import Foundation

/// 调用点补参时，按参数类型生成字面量（与 KoBasicParamType 策略一致）。
enum KoParamLiteralDefaults {
    static func literal(forTypeText typeText: String, seed: UInt64? = nil, permitNil: Bool = true) -> String? {
        var rng = seed.map { KoSeededRNG(seed: $0) } ?? KoSeededRNG(seed: fnv1a64(typeText))
        let base = typeText.trimmingCharacters(in: .whitespacesAndNewlines)
        let optional = base.hasSuffix("?")
        let stripped = optional ? String(base.dropLast()) : base
        if optional, stripped.isEmpty || stripped == "Void" {
            return permitNil ? "nil" : nil
        }
        if isDictionaryType(stripped) || stripped.contains("NSDictionary") || stripped.contains("NSMutableDictionary") {
            return optional && permitNil ? "nil" : "[:]"
        }
        if stripped.hasPrefix("[") {
            return optional && permitNil ? "nil" : "[]"
        }
        if base.hasPrefix("@escaping (") || stripped.contains("->") {
            return "{ _ in }"
        }
        if optional, !permitNil {
            if stripped.contains("String") {
                return "\"\""
            }
            if stripped.contains("Bool") {
                return "false"
            }
            if stripped.contains("CGFloat") || stripped.contains("Double") {
                return "0"
            }
            if stripped.contains("UInt") {
                return "0"
            }
            if stripped.contains("Int") {
                return "0"
            }
            if isReferenceType(stripped) {
                return nil
            }
            return "0"
        }
        if optional {
            return "nil"
        }
        if stripped == "Data" {
            return nil
        }
        if stripped.contains("String") {
            return KoBasicParamType.string.callLiteral(rng: &rng)
        }
        if base.contains("Bool") {
            return KoBasicParamType.bool.callLiteral(rng: &rng)
        }
        if base.contains("CGFloat") || base.contains("Double") {
            return KoBasicParamType.double.callLiteral(rng: &rng)
        }
        if base.contains("UInt") {
            return KoBasicParamType.uint.callLiteral(rng: &rng)
        }
        if base.contains("Int") {
            return KoBasicParamType.int.callLiteral(rng: &rng)
        }
        if isReferenceType(base) {
            return base.hasSuffix("?") && permitNil ? "nil" : nil
        }
        return "0"
    }

    static func literalOrZero(forTypeText typeText: String, seed: UInt64? = nil) -> String {
        literal(forTypeText: typeText, seed: seed, permitNil: false)
            ?? literal(forTypeText: typeText, seed: seed)
            ?? "0"
    }

    /// 调用点补参：可选类型不用 `nil`，避免 `ko_set`/`ko_setHost` 误删键。
    static func literalForCallFill(forTypeText typeText: String, seed: UInt64? = nil) -> String {
        let raw = literal(forTypeText: typeText, seed: seed, permitNil: false)
            ?? literalOrZero(forTypeText: typeText, seed: seed)
        return sanitizeCallFillLiteral(raw, seed: seed)
    }

    /// 避免 `F1`/`2D` 等短 hex 占位串进入 validate 门禁。
    static func sanitizeCallFillLiteral(_ raw: String, seed: UInt64? = nil) -> String {
        let inner = raw.trimmingCharacters(in: .whitespaces)
        let stripped: String
        if inner.hasPrefix("\""), inner.hasSuffix("\""), inner.count >= 2 {
            stripped = String(inner.dropFirst().dropLast())
        } else {
            stripped = inner
        }
        if KoTransformValidator.placeholderStringLiterals.contains(stripped)
            || (stripped.count <= 3 && raw.contains("\""))
        {
            let tag = String(format: "%04X", UInt32(truncatingIfNeeded: seed ?? fnv1a64(stripped)))
            return "\"ko\(tag)\""
        }
        return raw
    }

    static func isDictionaryType(_ typeText: String) -> Bool {
        let stripped = typeText
            .replacingOccurrences(of: "?", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        if stripped.contains("NSDictionary") || stripped.contains("NSMutableDictionary") {
            return true
        }
        return typeText.contains("[") && typeText.contains(":")
    }

    static func isReferenceType(_ typeText: String) -> Bool {
        let stripped = typeText
            .replacingOccurrences(of: "?", with: "")
            .replacingOccurrences(of: "@escaping ", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        guard let first = stripped.first, first.isUppercase else { return false }
        let primitives: Set<String> = ["String", "Bool", "Int", "UInt", "Double", "CGFloat", "Float", "Data"]
        return !primitives.contains(where: { stripped.hasPrefix($0) })
    }

    private static func fnv1a64(_ text: String) -> UInt64 {
        var hash: UInt64 = 0xCBF2_9CE4_8422_2325
        for byte in text.utf8 {
            hash ^= UInt64(byte)
            hash &*= 0x0000_0100_0000_01B3
        }
        return hash == 0 ? 0x9E37_79B9_7F4A_7C15 : hash
    }
}
