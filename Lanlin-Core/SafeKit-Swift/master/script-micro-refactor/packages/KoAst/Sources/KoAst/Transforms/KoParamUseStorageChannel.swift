import Foundation

/// param_use_templates 写入/读取通道：UserDefaults 或项目 `ko_set` / `ko_get`。
enum KoParamUseStorageChannel: Equatable {
    /// 与 `KoMethodSignatureIndex.callSiteParams` 对 `ko_get` 的 `layout`/`amount` 补参字面量一致。
    /// 与 `KoParamUseKoStorageSyntaxApplier` / sync 目录 `ko_get` 补参一致。
    static let koGetSyntheticSuffixForAST: String = {
        let color = KoParamLiteralDefaults.literalOrZero(
            forTypeText: "CGFloat",
            seed: fnv("ko_get", "layout")
        )
        let handler = KoParamLiteralDefaults.literalOrZero(
            forTypeText: "String",
            seed: fnv("ko_get", "amount")
        )
        return ", color: \(color), handler: \(handler)"
    }()
    case userDefaults
    /// `receiver` 为空时用裸 `ko_get`/`ko_set`；否则为 `KoKernel.ko_shared` 或 regroup 宿主上的 kernel 属性名（如 `ko_host`）。
    case koContext(receiver: String)

    static func pick(rng: inout KoSeededRNG, koReceiver: String = "", koProbabilityPercent: Int = 50) -> Self {
        if KoAstConfig.shared.callSiteV2.disableRegexParamUseChannel {
            return .userDefaults
        }
        return rng.chance(koProbabilityPercent) ? .koContext(receiver: koReceiver) : .userDefaults
    }

    func apply(to lines: [String]) -> [String] {
        switch self {
        case .userDefaults:
            return lines
        case .koContext(let receiver):
            return KoParamUseKoStorageSyntaxApplier.apply(lines: lines, receiver: receiver)
        }
    }

    /// 模板行 parse 失败时回退（仅 ko 通道）。
    static func applyRegexLegacy(line: String, receiver: String) -> String {
        rewriteUserDefaultsToKo(line, receiver: receiver)
    }

    private static let replacements: [(pattern: String, template: String)] = [
        // 模板临时键清除：仅用于 synthetic 参数名（非 host/scene 等业务键）
        (#"UserDefaults\.standard\.removeObject\(forKey: ([^)]+)\)"#, "$ko_set($1, \"\")"),
        (#"UserDefaults\.standard\.set\((.+), forKey: ([^)]+)\)"#, "$ko_set($2, $1)"),
        (#"UserDefaults\.standard\.string\(forKey: ([^)]+)\)"#, "($ko_get($1$ko_get_inner) as? String)"),
        (#"UserDefaults\.standard\.data\(forKey: ([^)]+)\)"#, "($ko_get($1$ko_get_inner) as? Data)"),
        (#"UserDefaults\.standard\.array\(forKey: ([^)]+)\)"#, "($ko_get($1$ko_get_inner) as? [Any])"),
        (#"UserDefaults\.standard\.dictionary\(forKey: ([^)]+)\)"#, "($ko_get($1$ko_get_inner) as? [String: Any])"),
        (#"UserDefaults\.standard\.object\(forKey: ([^)]+)\)"#, "$ko_get($1$ko_get_inner)"),
    ]

    private static func rewriteUserDefaultsToKo(_ line: String, receiver: String) -> String {
        let callPrefix = receiver.isEmpty ? "" : receiver + "."
        var result = line
        for rule in replacements {
            guard let regex = try? NSRegularExpression(pattern: rule.pattern) else { continue }
            let template = rule.template
                .replacingOccurrences(of: "$ko_get_inner", with: koGetSyntheticSuffixForAST)
                .replacingOccurrences(of: "$ko_set", with: callPrefix + "ko_set")
                .replacingOccurrences(of: "$ko_get", with: callPrefix + "ko_get")
            let range = NSRange(result.startIndex..., in: result)
            result = regex.stringByReplacingMatches(in: result, range: range, withTemplate: template)
        }
        return ensureKoGetSyntheticArgs(in: result)
    }

    /// 兜底：模板行里仍有单参 `ko_get(key)` 时补上 `color`/`handler`（与 sync 目录一致）。
    private static func ensureKoGetSyntheticArgs(in line: String) -> String {
        guard let regex = try? NSRegularExpression(pattern: #"ko_get\(([^)]*)\)"#) else { return line }
        let ns = line as NSString
        let fullRange = NSRange(location: 0, length: ns.length)
        var result = line
        let matches = regex.matches(in: line, range: fullRange).reversed()
        for match in matches {
            guard match.numberOfRanges > 1 else { continue }
            let innerRange = match.range(at: 1)
            let inner = ns.substring(with: innerRange)
            if inner.contains("color:") || inner.contains("handler:") { continue }
            let replacement = inner + koGetSyntheticSuffixForAST
            if let swiftRange = Range(innerRange, in: result) {
                result.replaceSubrange(swiftRange, with: replacement)
            }
        }
        return result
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
