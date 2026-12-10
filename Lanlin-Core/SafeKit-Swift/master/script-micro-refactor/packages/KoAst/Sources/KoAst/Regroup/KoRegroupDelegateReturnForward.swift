import Foundation

/// regroup delegate → logic 转发：补 `return`，并对 return-wrap 后的集合 / carrier 返回值 unwrap。
enum KoRegroupDelegateReturnForward {
    static func buildIndex(fromDirectory directory: URL) -> KoRegroupDelegateReturnIndex {
        guard let urls = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter({ $0.pathExtension == "swift" }) else {
            return KoRegroupDelegateReturnIndex(logicReturnTypes: [:], carrierPayloadByStruct: [:])
        }

        var logicReturnTypes: [String: String] = [:]
        for url in urls {
            let text = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            let file = KoSourceFile(url: url, relativePath: url.lastPathComponent, text: text)
            let tree = KoSyntaxParser.parse(file: file)
            for method in KoReturnWrapMethodCollector(file: file.relativePath).collect(tree: tree) {
                guard let type = method.returnTypeText?.trimmingCharacters(in: .whitespacesAndNewlines),
                      !type.isEmpty
                else { continue }
                logicReturnTypes[method.name] = type
            }
        }

        let carrierPayloadByStruct = scanCarrierPayloadProperties(in: urls)
        return KoRegroupDelegateReturnIndex(
            logicReturnTypes: logicReturnTypes,
            carrierPayloadByStruct: carrierPayloadByStruct
        )
    }

    static func forwardStatement(
        call: String,
        delegateMethod: KoRegroupDelegateMethodPlan,
        logicMethod: String,
        index: KoRegroupDelegateReturnIndex
    ) -> String {
        guard let delegateReturn = parseDelegateReturnType(delegateMethod.signatureText) else {
            return call
        }
        guard let logicReturn = index.logicReturnTypes[logicMethod] else {
            return "return \(call)"
        }
        if typesMatch(delegateReturn, logicReturn) {
            return "return \(call)"
        }
        if let suffix = inferUnwrapSuffix(
            delegateReturn: delegateReturn,
            logicReturn: logicReturn,
            carrierPayloadByStruct: index.carrierPayloadByStruct
        ) {
            return "return (\(call)\(suffix))"
        }
        return "return \(call)"
    }

    // MARK: - Parsing

    static func parseDelegateReturnType(_ signatureText: String) -> String? {
        guard let arrow = signatureText.range(of: "->") else { return nil }
        var tail = String(signatureText[arrow.upperBound...])
            .trimmingCharacters(in: .whitespacesAndNewlines)
        if let brace = tail.firstIndex(of: "{") {
            tail = String(tail[..<brace]).trimmingCharacters(in: .whitespacesAndNewlines)
        }
        return tail.isEmpty ? nil : tail
    }

    private static func scanCarrierPayloadProperties(in urls: [URL]) -> [String: String] {
        guard let regex = try? NSRegularExpression(
            pattern: #"(?:struct|class) (KoRRet_[A-F0-9]{4})\s*\{\s*var (\w+):"#
        ) else { return [:] }
        var result: [String: String] = [:]
        for url in urls {
            let text = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            let ns = text as NSString
            for match in regex.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
                guard match.numberOfRanges >= 3,
                      let structRange = Range(match.range(at: 1), in: text),
                      let propRange = Range(match.range(at: 2), in: text)
                else { continue }
                result[String(text[structRange])] = String(text[propRange])
            }
        }
        return result
    }

    // MARK: - Unwrap inference

    private static func inferUnwrapSuffix(
        delegateReturn: String,
        logicReturn: String,
        carrierPayloadByStruct: [String: String]
    ) -> String? {
        let expected = normalizeType(delegateReturn)
        let actual = normalizeType(logicReturn)

        if let first = firstTupleElementType(actual), typesMatch(expected, first) {
            return ".0"
        }

        if actual == "[String: Any]" || actual == "[String : Any]" {
            if KoReturnWrapTypeAnalysis.isOptionalType(expected) {
                let stripped = KoReturnWrapTypeAnalysis.optionalStrippedType(expected)
                return "[\"ko_v0\"] as? \(stripped)"
            }
            return "[\"ko_v0\"] as! \(expected)"
        }

        if actual == "[\(expected)]" {
            return KoReturnWrapTypeAnalysis.isOptionalType(expected)
                ? ".first.flatMap({ $0 })"
                : ".first!"
        }

        if actual == "Set<\(expected)>" {
            return KoReturnWrapTypeAnalysis.isOptionalType(expected)
                ? ".first.flatMap({ $0 })"
                : ".first!"
        }

        if actual.hasPrefix("KoRRet_") {
            if let property = carrierPayloadByStruct[actual] {
                return ".\(property)"
            }
        }

        return nil
    }

    private static func firstTupleElementType(_ tupleType: String) -> String? {
        let trimmed = normalizeType(tupleType)
        guard trimmed.hasPrefix("("), trimmed.hasSuffix(")") else { return nil }
        var depth = 0
        var start = trimmed.index(after: trimmed.startIndex)
        for index in trimmed.indices {
            let ch = trimmed[index]
            if ch == "(" { depth += 1 }
            if ch == ")" { depth -= 1 }
            if ch == ",", depth == 1 {
                return normalizeType(String(trimmed[start..<index]))
            }
        }
        return nil
    }

    private static func typesMatch(_ lhs: String, _ rhs: String) -> Bool {
        normalizeType(lhs) == normalizeType(rhs)
    }

    private static func normalizeType(_ text: String) -> String {
        text.trimmingCharacters(in: .whitespacesAndNewlines)
            .replacingOccurrences(of: " ,", with: ",")
            .replacingOccurrences(of: ", ", with: ",")
    }
}

struct KoRegroupDelegateReturnIndex {
    let logicReturnTypes: [String: String]
    let carrierPayloadByStruct: [String: String]
}
