import Foundation

/// `ko_set("key") { show in`：从同文件 `ko_get("key") as? ((T) -> Void)` 推断 closure 参数类型。
enum KoRegroupKoSetClosureTypeIndex {
    static func build(from source: String) -> [String: String] {
        guard let regex = try? NSRegularExpression(
            pattern: #"ko_get\("([^"]+)"\)\s*as\?\s*\(\(([^)]+)\)\s*->\s*Void\)"#
        ) else { return [:] }
        let ns = source as NSString
        var result: [String: String] = [:]
        for match in regex.matches(in: source, range: NSRange(location: 0, length: ns.length)) {
            guard match.numberOfRanges >= 3,
                  let keyRange = Range(match.range(at: 1), in: source),
                  let typeRange = Range(match.range(at: 2), in: source)
            else { continue }
            let key = String(source[keyRange])
            let type = String(source[typeRange]).trimmingCharacters(in: .whitespacesAndNewlines)
            guard !key.isEmpty, !type.isEmpty else { continue }
            result[key] = type
        }
        return result
    }
}

enum KoRegroupKoSetClosureTyping {
    static func apply(to body: String, keyTypes: [String: String]) -> String {
        var result = body
        if !keyTypes.isEmpty {
            for (key, type) in keyTypes {
                let escapedKey = NSRegularExpression.escapedPattern(for: key)
                guard let regex = try? NSRegularExpression(
                    pattern: #"ko_set\("\#(escapedKey)"\)\s*\{\s*(\[[^\]]+\]\s*)?(\w+)\s+in"#
                ) else { continue }
                let ns = result as NSString
                let matches = regex.matches(in: result, range: NSRange(location: 0, length: ns.length)).reversed()
                for match in matches {
                    guard match.numberOfRanges >= 3,
                          match.range(at: 2).location != NSNotFound,
                          let paramRange = Range(match.range(at: 2), in: result),
                          let fullRange = Range(match.range, in: result)
                    else { continue }
                    let param = String(result[paramRange])
                    if param.contains(":") { continue }
                    let capture: String
                    if match.range(at: 1).location != NSNotFound,
                       let captureRange = Range(match.range(at: 1), in: result)
                    {
                        capture = String(result[captureRange])
                    } else {
                        capture = ""
                    }
                    let replacement = "ko_set(\"\(key)\") { \(capture)(\(param): \(type)) in"
                    result.replaceSubrange(fullRange, with: replacement)
                }
            }
        }
        return repairOrphanedSelfGuard(in: result)
    }

    /// `[weak self]` 被误删后 `guard let self` 会编译失败；补回常见 capture 或去掉无效 self 绑定。
    private static func repairOrphanedSelfGuard(in body: String) -> String {
        guard body.contains("guard let self"), !body.contains("[weak self") else { return body }

        if body.contains("guard let self, let vc else"),
           let regex = try? NSRegularExpression(
               pattern: #"\{\s*(\([^)]+\))\s+in\s*\n(\s*)guard let self, let vc else"#
           )
        {
            let ns = body as NSString
            if let match = regex.firstMatch(in: body, range: NSRange(location: 0, length: ns.length)),
               match.numberOfRanges >= 3,
               let fullRange = Range(match.range, in: body),
               let paramRange = Range(match.range(at: 1), in: body),
               let indentRange = Range(match.range(at: 2), in: body)
            {
                let params = String(body[paramRange])
                let indent = String(body[indentRange])
                let replacement = "{ [weak self, weak vc] \(params) in\n\(indent)guard let self, let vc else"
                var result = body
                result.replaceSubrange(fullRange, with: replacement)
                return result
            }
        }

        var result = body
        result = result.replacingOccurrences(of: "guard let self, let vc else", with: "guard let vc else")
        result = result.replacingOccurrences(of: "guard let self, ", with: "guard ")
        result = result.replacingOccurrences(of: "guard let self else { return }", with: "")
        return result
    }
}
