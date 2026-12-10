import Foundation

/// 从 `func foo(bar x: Int, completion: @escaping (Bool) -> Void)` 或裸参列表解析形参（尊重括号/尖括号/方括号嵌套）。
enum KoSignatureParamParser {
    struct ParsedParam {
        let label: String
        let name: String
        let typeText: String
        let isInout: Bool
    }

    static func parameterListInner(from signature: String) -> String? {
        guard let open = signature.firstIndex(of: "(") else { return nil }
        guard let close = matchingCloseParen(in: signature, from: open) else { return nil }
        return String(signature[signature.index(after: open)..<close])
            .trimmingCharacters(in: .whitespaces)
    }

    private static func matchingCloseParen(in text: String, from open: String.Index) -> String.Index? {
        guard text[open] == "(" else { return nil }
        var depth = 0
        var index = open
        while index < text.endIndex {
            let ch = text[index]
            if ch == "(" { depth += 1 }
            if ch == ")" {
                depth -= 1
                if depth == 0 { return index }
            }
            index = text.index(after: index)
        }
        return nil
    }

    static func parseParameters(_ signatureOrParamList: String) -> [ParsedParam] {
        let trimmed = signatureOrParamList.trimmingCharacters(in: .whitespaces)
        guard !trimmed.isEmpty else { return [] }

        var results: [ParsedParam] = []
        var current = ""
        var depth = 0
        var index = trimmed.startIndex
        while index < trimmed.endIndex {
            let char = trimmed[index]
            if char == "(" || char == "<" || char == "[" { depth += 1 }
            if char == ")" || char == "]" { depth -= 1 }
            if char == ">" {
                let prev = index > trimmed.startIndex ? trimmed[trimmed.index(before: index)] : Character(" ")
                if prev != "-" { depth -= 1 }
            }
            if char == ",", depth == 0 {
                if let parsed = parseOneParam(current) { results.append(parsed) }
                current = ""
                index = trimmed.index(after: index)
                continue
            }
            current.append(char)
            index = trimmed.index(after: index)
        }
        if let parsed = parseOneParam(current) { results.append(parsed) }
        return results
    }

    /// `bar x: Int` → `bar: x`；`_ body: Any` → `body`
    static func callArgs(fromParameterList paramList: String) -> String {
        parseParameters(paramList).map(callArgExpression).joined(separator: ", ")
    }

    static func callArgsFromSignature(_ signature: String) -> String {
        guard let inner = parameterListInner(from: signature), !inner.isEmpty else { return "" }
        return callArgs(fromParameterList: inner)
    }

    private static func callArgExpression(for param: ParsedParam) -> String {
        let expr = param.isInout ? "&\(param.name)" : param.name
        if param.label == "_" { return expr }
        return "\(param.label): \(expr)"
    }

    private static func parseOneParam(_ chunk: String) -> ParsedParam? {
        let part = chunk.trimmingCharacters(in: .whitespaces)
        guard !part.isEmpty else { return nil }

        var isInout = false
        var text = part
        if text.hasPrefix("inout ") {
            isInout = true
            text = String(text.dropFirst(6))
        }

        let label: String
        let name: String
        var typeText: String

        if let colon = text.firstIndex(of: ":") {
            let left = String(text[..<colon]).trimmingCharacters(in: .whitespaces)
            typeText = String(text[text.index(after: colon)...]).trimmingCharacters(in: .whitespaces)
            if typeText.hasPrefix("inout ") {
                isInout = true
                typeText = String(typeText.dropFirst(6)).trimmingCharacters(in: .whitespaces)
            }
            if left == "_" {
                label = "_"
                name = typeNameFirstIdentifier(typeText) ?? "arg"
            } else if left.hasPrefix("_ ") {
                label = "_"
                name = String(left.dropFirst(2))
            } else {
                let pieces = left.split(separator: " ", maxSplits: 1).map(String.init)
                label = pieces.first ?? "_"
                name = pieces.count > 1 ? pieces[1] : label
            }
        } else {
            label = "_"
            name = text
            typeText = "Int"
        }

        return ParsedParam(label: label, name: name, typeText: typeText, isInout: isInout)
    }

    private static func typeNameFirstIdentifier(_ type: String) -> String? {
        type.split { !$0.isLetter && !$0.isNumber && $0 != "_" }.first.map(String.init)
    }
}
