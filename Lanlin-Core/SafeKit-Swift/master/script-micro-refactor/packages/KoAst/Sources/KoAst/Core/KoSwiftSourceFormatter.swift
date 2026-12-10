import Foundation
import SwiftBasicFormat
import SwiftParser
import SwiftSyntax

enum KoSwiftSourceFormatter {
    private static let indentationWidth = 4

    // MARK: - Runner / transform 写回（默认）

    /// 提交前 baseline、params/split 写回：不跑 BasicFormat，避免打乱 guard 续行、switch 单行 case 等。
    static func formatRunnerBaseline(_ source: String) -> String {
        guard !source.isEmpty else { return source }
        var text = collapseExcessiveBlankLines(source)
        text = repairOptionalChainingSubscriptSpacing(text)
        text = repairChainedMemberSpacing(text)
        text = repairPostfixForceUnwrapSpacing(text)
        text = repairOptionalChainingMemberSpacing(text)
        text = repairKernelPropertyEqualitySpacing(text)
        text = repairIdentifierElseSpacing(text)
        text = repairNSObjectSelfHashGate(text)
        text = expandSingleLineElseBodies(text)
        return collapseExcessiveBlankLines(text)
    }

    /// 防止调用点同步/重打印产生成批空行（连续空行保留最多 2 行）。
    static func collapseExcessiveBlankLines(_ source: String) -> String {
        guard source.contains("\n\n\n") else { return source }
        var result = ""
        result.reserveCapacity(source.count)
        var consecutiveNewlines = 0
        for ch in source {
            if ch == "\n" {
                consecutiveNewlines += 1
                if consecutiveNewlines <= 2 {
                    result.append(ch)
                }
            } else {
                consecutiveNewlines = 0
                result.append(ch)
            }
        }
        return result
    }

    // MARK: - Regroup 生成物（全量排版）

    /// 仅用于 regroup 输出目录等本身未排版的生成代码。
    static func formatSource(_ source: String) -> String {
        guard !source.isEmpty else { return source }
        let pre = collapseExcessiveBlankLines(source)
        let normalized = KoSwiftIndentNormalizer.normalize(pre, width: indentationWidth)
        let tree = Parser.parse(source: normalized)
        let inferredWidth = BasicFormat.inferIndentation(of: tree) ?? .spaces(indentationWidth)
        var formatted = tree.formatted(using: BasicFormat(indentationWidth: inferredWidth)).description
        formatted = repairOptionalChainingSubscriptSpacing(formatted)
        formatted = repairChainedMemberSpacing(formatted)
        formatted = repairPostfixForceUnwrapSpacing(formatted)
        formatted = repairOptionalChainingMemberSpacing(formatted)
        if !formatted.hasSuffix("\n") {
            formatted += "\n"
        }
        return collapseExcessiveBlankLines(formatted)
    }

    // MARK: - Repairs

    /// BasicFormat 会把 `expr?[i]` 打成 `expr? [i]`；保留 `as? [`、`?? [:]`。
    static func repairOptionalChainingSubscriptSpacing(_ source: String) -> String {
        guard source.contains("? [") else { return source }

        var output = ""
        output.reserveCapacity(source.count)
        var index = source.startIndex

        while index < source.endIndex {
            if source[index] == "?",
               index > source.startIndex,
               source[source.index(before: index)] != "?",
               source.index(after: index) < source.endIndex,
               source[source.index(after: index)] == " ",
               let bracketIndex = source.index(index, offsetBy: 2, limitedBy: source.endIndex),
               bracketIndex < source.endIndex,
               source[bracketIndex] == "[",
               !isTypeOptionalCast(in: source, questionMark: index) {
                output.append("?[")
                index = source.index(after: bracketIndex)
                continue
            }
            output.append(source[index])
            index = source.index(after: index)
        }
        return output
    }

    static func repairChainedMemberSpacing(_ source: String) -> String {
        source
            .replacingOccurrences(of: "} .", with: "}.")
            .replacingOccurrences(of: ") .", with: ").")
    }

    /// BasicFormat / 写回把 `)?.member` 打成 `)? .member` 或 `) ? .member`，
    /// 后者会被编译器当成残缺三元表达式（expected ':' after '? ...'）。
    /// 仅修复「`)` 紧跟 optional member」形态；保留 `(cond) ? .a : .b`。
    static func repairOptionalChainingMemberSpacing(_ source: String) -> String {
        guard source.contains("?") else { return source }
        var result = source
        // `)? .foo` / `)?  .foo`
        result = result.replacingOccurrences(
            of: #"\)\?\s+\."#,
            with: ")?.",
            options: .regularExpression
        )
        // return-wrap 后常见：`.0) ? .foo`（无三元冒号）
        result = result.replacingOccurrences(
            of: #"\.0\)\s+\?\s+\."#,
            with: ".0)?.",
            options: .regularExpression
        )
        // `) ?.foo`
        result = result.replacingOccurrences(
            of: #"\)\s+\?\."#,
            with: ")?.",
            options: .regularExpression
        )
        return result
    }

    /// `) !` / `)\n !` — postfix `!` 不能与前缀表达式分离，否则 `'!' is not a binary operator`。
    static func repairPostfixForceUnwrapSpacing(_ source: String) -> String {
        guard source.contains(" !") || source.contains(")\n") else { return source }
        var result = source
        result = result.replacingOccurrences(
            of: #"\)\s*\n\s*!(?!=)"#,
            with: ")!",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"\)\s+!(?!=)"#,
            with: ")!",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"\]\s+!(?!=)"#,
            with: "]!",
            options: .regularExpression
        )
        return result
    }

    /// regroup qualify 后 `KoKernel.ko_shared.ko_ctxKey==` / 换行拆开 `nil` 会导致编译失败。
    static func repairKernelPropertyEqualitySpacing(_ source: String) -> String {
        guard source.contains("==") || source.contains("!=") else { return source }
        var result = source
        result = result.replacingOccurrences(
            of: #"(KoKernel\.ko_shared\.ko_\w+)==\s*\n\s*(nil)"#,
            with: "$1 == $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(KoKernel\.ko_shared\.ko_\w+)!=(?!=)"#,
            with: "$1 != ",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(KoKernel\.ko_shared\.ko_\w+)==(?!=)"#,
            with: "$1 == ",
            options: .regularExpression
        )
        return result
    }

    /// `sublayerselse` / `)else` — guard/if 条件与 `else` 被 control-flow 或写回粘在一起时补空格。
    static func repairIdentifierElseSpacing(_ source: String) -> String {
        guard source.contains("else") else { return source }
        guard let regex = try? NSRegularExpression(pattern: #"([\w\)\]])(else\s*\{)"#) else {
            return source
        }
        let range = NSRange(source.startIndex..., in: source)
        return regex.stringByReplacingMatches(
            in: source,
            range: range,
            withTemplate: "$1 $2"
        )
    }

    /// AI gate：`layers.count &+ self.hash` 需要 NSObject `hash`（Int），非 Hashable.hash(into:)。
    static func repairNSObjectSelfHashGate(_ source: String) -> String {
        guard source.contains("self.hash") else { return source }
        if source.contains("viewDraft") {
            return source.replacingOccurrences(
                of: #"\bself\.hash\b"#,
                with: "(viewDraft as AnyObject).hash",
                options: .regularExpression
            )
        }
        return source.replacingOccurrences(
            of: #"\bself\.hash\b"#,
            with: "(self as AnyObject?)?.hash ?? 0",
            options: .regularExpression
        )
    }

    /// `guard … else { return }` → 多行 else（仅单行 return/break/continue）。
    static func expandSingleLineElseBodies(_ source: String) -> String {
        guard source.contains("else {") else { return source }

        let patterns: [(String, String)] = [
            (
                #"(?m)^(\s*)else \{ (return(?:\s+[^}]+)?|break|continue) \}\s*$"#,
                "$1else {\n$1    $2\n$1}"
            ),
            (
                #"(?m)^(\s*)(guard\b[^\n]+ else) \{ (return(?:\s+[^}]+)?|break|continue) \}\s*$"#,
                "$1$2 {\n$1    $3\n$1}"
            ),
        ]

        var text = source
        for (pattern, template) in patterns {
            guard let regex = try? NSRegularExpression(pattern: pattern) else { continue }
            while let match = regex.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) {
                let replacement = regex.replacementString(for: match, in: text, offset: 0, template: template)
                let next = (text as NSString).replacingCharacters(in: match.range, with: replacement)
                if next == text { break }
                text = next
            }
        }
        return text
    }

    private static func isTypeOptionalCast(in source: String, questionMark: String.Index) -> Bool {
        let prefix = String(source[..<questionMark]).trimmingCharacters(in: .whitespaces)
        return prefix.hasSuffix("as") || prefix.hasSuffix("is")
    }

    @discardableResult
    static func formatFile(at url: URL) throws -> Bool {
        let source = try String(contentsOf: url, encoding: .utf8)
        let formatted = formatSource(source)
        guard formatted != source else { return false }
        try formatted.write(to: url, atomically: true, encoding: .utf8)
        return true
    }

    @discardableResult
    static func formatSwiftFiles(in directory: URL) throws -> Int {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        )
        .filter { $0.pathExtension == "swift" }
        .sorted { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }
        return try formatSwiftFiles(at: urls)
    }

    /// 仅对改动文件做 baseline 修补（func-wrapper 等增量步骤用，避免全量 BasicFormat）。
    @discardableResult
    static func formatSwiftFiles(at urls: [URL]) throws -> Int {
        var changed = 0
        for url in urls.sorted(by: { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }) {
            let source = try String(contentsOf: url, encoding: .utf8)
            let formatted = formatRunnerBaseline(source)
            guard formatted != source else { continue }
            try formatted.write(to: url, atomically: true, encoding: .utf8)
            changed += 1
        }
        return changed
    }

    @discardableResult
    static func formatSwiftFilesLegacyFullFormat(in directory: URL) throws -> Int {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        )
        .filter { $0.pathExtension == "swift" }
        .sorted { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }

        var changed = 0
        for url in urls {
            if try formatFile(at: url) {
                changed += 1
            }
        }
        return changed
    }

    /// regroup 写回：不用 BasicFormat，避免 `inout` 形参被重排到非 `inout` 参数之后导致调用点实参错位。
    @discardableResult
    static func formatRegroupSwiftFiles(in directory: URL) throws -> Int {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        )
        .filter { $0.pathExtension == "swift" }
        .sorted { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }

        var changed = 0
        for url in urls {
            let source = try String(contentsOf: url, encoding: .utf8)
            let formatted = formatRunnerBaseline(source)
            guard formatted != source else { continue }
            try formatted.write(to: url, atomically: true, encoding: .utf8)
            changed += 1
        }
        return changed
    }
}

/// 仅 regroup 生成代码使用：按括号深度重算缩进后再 BasicFormat。
private enum KoSwiftIndentNormalizer {
    static func normalize(_ source: String, width: Int) -> String {
        var depth = 0
        var output: [String] = []
        output.reserveCapacity(source.components(separatedBy: "\n").count)

        for line in source.components(separatedBy: "\n") {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            if trimmed.isEmpty {
                output.append("")
                continue
            }

            var indentDepth = depth
            if opensWithClosingDelimiter(trimmed) {
                indentDepth = max(0, depth - 1)
            }

            let indent = String(repeating: " ", count: indentDepth * width)
            output.append(indent + trimmed)
            depth = max(0, depth + braceDelta(in: trimmed))
        }

        return output.joined(separator: "\n")
    }

    private static func opensWithClosingDelimiter(_ line: String) -> Bool {
        guard let first = line.first else { return false }
        return first == "}" || first == ")" || first == "]"
    }

    private static func braceDelta(in line: String) -> Int {
        var delta = 0
        var inString = false
        let inLineComment = false
        var escape = false
        var index = line.startIndex

        while index < line.endIndex {
            let char = line[index]

            if inLineComment {
                break
            }

            if inString {
                if escape {
                    escape = false
                } else if char == "\\" {
                    escape = true
                } else if char == "\"" {
                    inString = false
                }
                index = line.index(after: index)
                continue
            }

            if char == "/" && line.index(after: index) < line.endIndex && line[line.index(after: index)] == "/" {
                break
            }

            switch char {
            case "\"":
                inString = true
            case "{", "(", "[":
                delta += 1
            case "}", ")", "]":
                delta -= 1
            default:
                break
            }

            index = line.index(after: index)
        }

        return delta
    }
}
