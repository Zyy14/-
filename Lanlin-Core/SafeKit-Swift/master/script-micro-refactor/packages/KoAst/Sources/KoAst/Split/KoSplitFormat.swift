import Foundation

/// 拆分生成代码的简易规范化：禁止一行多条语句
enum KoSplitFormat {
    static func formatLines(_ lines: [String]) -> [String] {
        lines.flatMap { formatLine($0) }
    }

    static func formatLine(_ line: String) -> [String] {
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        if trimmed.isEmpty { return [line] }

        if let expanded = expandSemicolonStatements(line) {
            return expanded
        }
        if let expanded = expandTrailingClosure(line) {
            return expanded
        }
        if let expanded = expandSingleLineIf(line) {
            return expanded
        }
        return [line]
    }

    /// `completion(false); return` → 两行
    private static func expandSemicolonStatements(_ line: String) -> [String]? {
        guard line.contains("; return") || line.contains("; continue") || line.contains("; break") else {
            return nil
        }
        let indent = String(line.prefix { $0 == " " || $0 == "\t" })
        let parts = line.split(separator: ";", omittingEmptySubsequences: false)
        guard parts.count > 1 else { return nil }
        return parts.map { part in
            let text = part.trimmingCharacters(in: .whitespaces)
            return text.isEmpty ? "" : indent + text
        }.filter { !$0.isEmpty }
    }

    /// `asyncAfter(...) { self.foo() }` → 闭包体换行
    private static func expandTrailingClosure(_ line: String) -> [String]? {
        guard let open = line.range(of: "{ ") ?? line.range(of: "{") else { return nil }
        let before = String(line[..<open.lowerBound])
        guard before.contains("DispatchQueue.main") || before.contains(".observe(") else { return nil }
        let afterBrace = line[open.upperBound...]
        guard let close = afterBrace.lastIndex(of: "}"), close == afterBrace.index(before: afterBrace.endIndex) else {
            return nil
        }
        let body = String(afterBrace[..<close]).trimmingCharacters(in: .whitespaces)
        guard !body.isEmpty, !body.contains("\n") else { return nil }
        let indent = String(line.prefix { $0 == " " || $0 == "\t" })
        let inner = indent + "    " + body
        if before.hasSuffix("{") {
            return [before, inner, indent + "}"]
        }
        return [before + "{", inner, indent + "}"]
    }

    /// `if let x = y { foo() }` → 多行
    private static func expandSingleLineIf(_ line: String) -> [String]? {
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        guard trimmed.hasPrefix("if "), trimmed.hasSuffix("}") else { return nil }
        guard let open = trimmed.range(of: " { ") else { return nil }
        let cond = String(trimmed[trimmed.index(trimmed.startIndex, offsetBy: 3)..<open.lowerBound])
        let body = String(trimmed[open.upperBound..<trimmed.index(before: trimmed.endIndex)])
        guard !body.contains("{"), !body.isEmpty else { return nil }
        let indent = String(line.prefix { $0 == " " || $0 == "\t" })
        return [
            indent + "if " + cond + " {",
            indent + "    " + body,
            indent + "}",
        ]
    }
}
