import SwiftParser
import SwiftSyntax

/// 将含嵌入 `\"` 的字符串字面量拆成 `+` 拼接，使 `"\""` 始终独立成行。
enum KoStringEscapedQuoteSplitter {
    static func rewrite(_ source: String) -> String {
        guard source.contains("\\\"") else { return source }
        let normalized = normalizeGluedAddOperators(in: source)
        guard needsRewrite(normalized) else {
            return normalized == source ? source : normalized
        }
        let tree = Parser.parse(source: normalized)
        let rewriter = Rewriter()
        let rewritten = rewriter.visit(tree)
        let output = rewritten.description
        let reflowed = quoteLiteralLineViolations(in: output).isEmpty
            ? output
            : reflowViolatingAddChainLines(in: output)
        return repairMissingPlusInAddChains(in: reflowed)
    }

    /// reflow 只拆违规行时，上一行可能留下 `"iapLog("` 等操作数，下一行 `"\\""` 缺 `+`。
    static func repairMissingPlusInAddChains(in source: String) -> String {
        var lines = source.components(separatedBy: "\n")
        var changed = false
        var index = 0
        while index < lines.count - 1 {
            let current = lines[index].trimmingCharacters(in: .whitespaces)
            guard !current.isEmpty, current.hasSuffix("\"") else {
                index += 1
                continue
            }
            var nextIndex = index + 1
            while nextIndex < lines.count, lines[nextIndex].trimmingCharacters(in: .whitespaces).isEmpty {
                nextIndex += 1
            }
            guard nextIndex < lines.count else {
                index += 1
                continue
            }
            let nextTrimmed = lines[nextIndex].trimmingCharacters(in: .whitespaces)
            guard nextTrimmed.hasPrefix("\""), !nextTrimmed.hasPrefix("+") else {
                index += 1
                continue
            }
            var chainFound = false
            for lookahead in (nextIndex + 1)..<min(lines.count, nextIndex + 6) {
                let probe = lines[lookahead].trimmingCharacters(in: .whitespaces)
                if probe.isEmpty { continue }
                if probe.hasPrefix("+") {
                    chainFound = true
                    break
                }
                if !probe.hasPrefix("\"") { break }
            }
            guard chainFound else {
                index += 1
                continue
            }
            let indent = String(lines[nextIndex].prefix(while: { $0 == " " || $0 == "\t" }))
            lines[nextIndex] = indent + "+ " + nextTrimmed
            changed = true
            index = nextIndex + 1
        }
        return changed ? lines.joined(separator: "\n") : source
    }

    /// `"\\""` 与相邻 `+` 粘连时 Swift 解析失败，先补空格再交给 AST reflow。
    static func normalizeGluedAddOperators(in source: String) -> String {
        let quoteLiteral = "\"\\\"\""
        var result = source
        result = result.replacingOccurrences(of: quoteLiteral + "+", with: quoteLiteral + " +")
        result = result.replacingOccurrences(of: "+" + quoteLiteral, with: "+ " + quoteLiteral)
        return result
    }

    /// AST reflow 未清掉违规行时，按 ` + ` 拆成每行一个操作数。
    private static func reflowViolatingAddChainLines(in source: String) -> String {
        let violations = quoteLiteralLineViolations(in: source)
        guard !violations.isEmpty else { return source }
        var lines = source.components(separatedBy: "\n")
        for violation in violations {
            guard let lineIndex = lines.firstIndex(where: { $0 == violation || $0.trimmingCharacters(in: .whitespaces) == violation.trimmingCharacters(in: .whitespaces) })
            else { continue }
            let line = lines[lineIndex]
            guard line.contains(" + "), line.contains(#""\"""#) else { continue }
            let indent = String(line.prefix(while: { $0 == " " || $0 == "\t" }))
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            guard trimmed.contains(" + ") else { continue }
            var parts: [String] = []
            var current = ""
            var inString = false
            var index = trimmed.startIndex
            while index < trimmed.endIndex {
                let ch = trimmed[index]
                if inString {
                    current.append(ch)
                    if ch == "\\" {
                        index = trimmed.index(after: index)
                        if index < trimmed.endIndex {
                            current.append(trimmed[index])
                        }
                    } else if ch == "\"" {
                        inString = false
                    }
                } else if ch == "\"" {
                    inString = true
                    current.append(ch)
                } else if ch == "+", trimmed.index(after: index) == trimmed.endIndex || trimmed[trimmed.index(after: index)] == " " {
                    let next = trimmed.index(after: index)
                    if next < trimmed.endIndex, trimmed[next] == " " {
                        let piece = current.trimmingCharacters(in: .whitespaces)
                        if !piece.isEmpty { parts.append(piece) }
                        current = ""
                        index = trimmed.index(after: next)
                        continue
                    }
                    current.append(ch)
                } else {
                    current.append(ch)
                }
                index = trimmed.index(after: index)
            }
            let tail = current.trimmingCharacters(in: .whitespaces)
            if !tail.isEmpty { parts.append(tail) }
            guard parts.count > 1 else { continue }
            let reflowed = parts.enumerated().map { offset, part in
                offset == 0 ? indent + part : indent + "+ " + part
            }
            lines[lineIndex] = reflowed[0]
            lines.insert(contentsOf: reflowed.dropFirst(), at: lineIndex + 1)
        }
        return lines.joined(separator: "\n")
    }

    /// 解码后全是 `\`、不含 `"`（如 `"\\"`、`"\\\\"`、`"\\\\\\\\"`）的 literal 一律不处理。
    static func isBackslashOnlyContent(_ content: String) -> Bool {
        !content.isEmpty && !content.contains("\"") && content.allSatisfy { $0 == "\\" }
    }

    /// 源码形式 `"\\..."`：引号之间每个字符都是 `\`。
    static func isBackslashOnlySourceText(_ text: String) -> Bool {
        let trimmed = text.trimmingCharacters(in: .whitespaces)
        guard trimmed.hasPrefix("\""), trimmed.hasSuffix("\""), trimmed.count >= 3 else { return false }
        let inner = trimmed.dropFirst().dropLast()
        return !inner.isEmpty && inner.allSatisfy { $0 == "\\" }
    }

    static func isBackslashOnlyLiteral(_ node: StringLiteralExprSyntax) -> Bool {
        if let content = decodedContent(of: node), isBackslashOnlyContent(content) {
            return true
        }
        return isBackslashOnlySourceText(node.trimmedDescription)
    }

    private static func needsRewrite(_ source: String) -> Bool {
        if !quoteLiteralLineViolations(in: source).isEmpty { return true }
        let tree = Parser.parse(source: source)
        final class Scanner: SyntaxVisitor {
            var needs = false

            override func visit(_ node: StringLiteralExprSyntax) -> SyntaxVisitorContinueKind {
                if !KoStringEscapedQuoteSplitter.isRawOrMultiline(node),
                   !KoStringEscapedQuoteSplitter.isBackslashOnlyLiteral(node),
                   KoStringEscapedQuoteSplitter.needsSplit(node)
                {
                    needs = true
                }
                return .skipChildren
            }

            override func visit(_ node: SequenceExprSyntax) -> SyntaxVisitorContinueKind {
                if KoStringEscapedQuoteSplitter.reflowAddChainIfNeeded(ExprSyntax(node), anchor: node) != nil {
                    needs = true
                }
                return .visitChildren
            }

            override func visit(_ node: InfixOperatorExprSyntax) -> SyntaxVisitorContinueKind {
                if KoStringEscapedQuoteSplitter.reflowAddChainIfNeeded(ExprSyntax(node), anchor: node) != nil {
                    needs = true
                }
                return .visitChildren
            }
        }
        let scanner = Scanner(viewMode: .sourceAccurate)
        scanner.walk(tree)
        return scanner.needs
    }

    /// 解码后的纯文本按 `"` 字符切分；引号字符单独成段。
    static func splitParts(_ content: String) -> [String] {
        guard content.contains("\"") else { return [content] }
        var parts: [String] = []
        var current = ""
        for ch in content {
            if ch == "\"" {
                if !current.isEmpty {
                    parts.append(current)
                    current = ""
                }
                parts.append("\"")
            } else {
                current.append(ch)
            }
        }
        if !current.isEmpty {
            parts.append(current)
        }
        return parts
    }

    /// 去掉 `"` 后只剩 `\`（如 `\"`、`\\"`）的也不拆分。
    private static func nonQuoteContentIsBackslashOnly(_ content: String) -> Bool {
        let stripped = content.replacingOccurrences(of: "\"", with: "")
        return !stripped.isEmpty && stripped.allSatisfy { $0 == "\\" }
    }

    /// 仅当解码后含 `"` 字符时才拆分；纯反斜杠（如 `"\\"`、`"\\\\"`）不处理。
    static func needsSplit(_ content: String) -> Bool {
        guard !isBackslashOnlyContent(content) else { return false }
        guard content.contains("\"") else { return false }
        if nonQuoteContentIsBackslashOnly(content) { return false }
        let quoteCount = content.filter { $0 == "\"" }.count
        if quoteCount == 1, content == "\"" { return false }
        return true
    }

    static func needsSplit(_ node: StringLiteralExprSyntax) -> Bool {
        guard node.representedLiteralValue != nil else { return false }
        guard !isBackslashOnlyLiteral(node) else { return false }
        guard let content = decodedContent(of: node) else { return false }
        return needsSplit(content)
    }

    static func decodedContent(of node: StringLiteralExprSyntax) -> String? {
        node.representedLiteralValue
    }

    static func isRawOrMultiline(_ node: StringLiteralExprSyntax) -> Bool {
        let quote = node.openingQuote.text
        return quote.contains("#") || quote.contains("\"\"\"")
    }

    static func makeStringLiteralExpr(_ text: String) -> StringLiteralExprSyntax {
        let source = swiftQuotedSource(for: text)
        let tree = Parser.parse(source: source)
        guard let literal = tree.statements.first?.item.as(StringLiteralExprSyntax.self) else {
            preconditionFailure("failed to build string literal for \(text.debugDescription)")
        }
        return literal
    }

    static func isStandaloneQuoteLiteral(_ node: StringLiteralExprSyntax) -> Bool {
        node.representedLiteralValue == "\"" && node.trimmedDescription == #""\"""#
    }

    static func makeConcatExpr(_ parts: [String], continuationIndent: String = "    ") -> ExprSyntax {
        let literals = parts.map { ExprSyntax(makeStringLiteralExpr($0)) }
        guard literals.count > 1 else { return literals[0] }
        var expr = literals[0]
        for index in 1..<literals.count {
            expr = ExprSyntax(
                InfixOperatorExprSyntax(
                    leftOperand: expr,
                    operator: BinaryOperatorExprSyntax(
                        leadingTrivia: .newlines(1) + .spaces(continuationIndent.count),
                        operator: .binaryOperator("+"),
                        trailingTrivia: .space
                    ),
                    rightOperand: literals[index]
                )
            )
        }
        return expr
    }

    /// 含 `\"` 的 literal 必须已拆成独立 `"\""`；且 `"\""` 所在行不得出现其他字符串字面量。
    static func quoteLiteralLineViolations(in source: String) -> [String] {
        let tree = Parser.parse(source: source)
        final class Visitor: SyntaxVisitor {
            var violations: [String] = []

            override func visit(_ node: StringLiteralExprSyntax) -> SyntaxVisitorContinueKind {
                guard KoStringEscapedQuoteSplitter.isStandaloneQuoteLiteral(node) else {
                    return .skipChildren
                }
                let line = lineText(for: node)
                let literalCount = countStringLiterals(on: line)
                if literalCount > 1 {
                    violations.append(line)
                }
                return .skipChildren
            }

            private let tree: SourceFileSyntax

            init(tree: SourceFileSyntax) {
                self.tree = tree
                super.init(viewMode: .sourceAccurate)
            }

            private func lineText(for node: StringLiteralExprSyntax) -> String {
                let location = node.startLocation(converter: SourceLocationConverter(fileName: "", tree: tree))
                let lines = tree.description.components(separatedBy: "\n")
                let index = max(0, min(location.line - 1, lines.count - 1))
                return lines[index]
            }

            private func countStringLiterals(on line: String) -> Int {
                var count = 0
                var index = line.startIndex
                while index < line.endIndex {
                    guard line[index] == "\"" else {
                        index = line.index(after: index)
                        continue
                    }
                    count += 1
                    index = line.index(after: index)
                    while index < line.endIndex {
                        if line[index] == "\\" {
                            index = line.index(index, offsetBy: 2, limitedBy: line.endIndex) ?? line.endIndex
                            continue
                        }
                        if line[index] == "\"" {
                            index = line.index(after: index)
                            break
                        }
                        index = line.index(after: index)
                    }
                }
                return count
            }
        }
        let visitor = Visitor(tree: tree)
        visitor.walk(tree)
        return visitor.violations
    }

    private static func isAddExpression(_ expr: ExprSyntax) -> Bool {
        if let infix = expr.as(InfixOperatorExprSyntax.self),
           let op = infix.operator.as(BinaryOperatorExprSyntax.self),
           op.operator.text == "+"
        {
            return true
        }
        if let seq = expr.as(SequenceExprSyntax.self) {
            let elements = Array(seq.elements)
            guard elements.count >= 3, elements.count % 2 == 1 else { return false }
            return elements.enumerated().allSatisfy { index, element in
                if index.isMultiple(of: 2) { return true }
                return element.as(BinaryOperatorExprSyntax.self)?.operator.text == "+"
            }
        }
        return false
    }

    private static func flattenAddChainExprs(_ expr: ExprSyntax) -> [ExprSyntax]? {
        if let tuple = expr.as(TupleExprSyntax.self), tuple.elements.count == 1,
           let inner = tuple.elements.first?.expression
        {
            return flattenAddChainExprs(inner)
        }
        guard isAddExpression(expr) else { return nil }
        if let infix = expr.as(InfixOperatorExprSyntax.self),
           let op = infix.operator.as(BinaryOperatorExprSyntax.self),
           op.operator.text == "+"
        {
            let left = flattenAddChainExprs(infix.leftOperand) ?? [infix.leftOperand]
            let right = flattenAddChainExprs(infix.rightOperand) ?? [infix.rightOperand]
            return left + right
        }
        if let seq = expr.as(SequenceExprSyntax.self) {
            let elements = Array(seq.elements)
            var parts: [ExprSyntax] = []
            for (index, element) in elements.enumerated() {
                if index.isMultiple(of: 2) {
                    if let nested = flattenAddChainExprs(element) {
                        parts.append(contentsOf: nested)
                    } else {
                        parts.append(element)
                    }
                } else {
                    guard let op = element.as(BinaryOperatorExprSyntax.self),
                          op.operator.text == "+"
                    else { return nil }
                }
            }
            return parts
        }
        return nil
    }

    private static func flattenAddChain(_ expr: ExprSyntax) -> [StringLiteralExprSyntax]? {
        guard let parts = flattenAddChainExprs(expr) else { return nil }
        var literals: [StringLiteralExprSyntax] = []
        for part in parts {
            guard let literal = part.as(StringLiteralExprSyntax.self) else { return nil }
            literals.append(literal)
        }
        return literals
    }

    private static func makeMultilineAddExpr(_ parts: [ExprSyntax], continuationIndent: String) -> ExprSyntax {
        guard parts.count > 1 else { return parts[0] }
        var expr = parts[0]
        for index in 1..<parts.count {
            expr = ExprSyntax(
                InfixOperatorExprSyntax(
                    leftOperand: expr,
                    operator: BinaryOperatorExprSyntax(
                        leadingTrivia: .newlines(1) + .spaces(continuationIndent.count),
                        operator: .binaryOperator("+"),
                        trailingTrivia: .space
                    ),
                    rightOperand: parts[index]
                )
            )
        }
        return expr
    }

    private static func containsStandaloneQuoteLiteral(in parts: [ExprSyntax]) -> Bool {
        parts.contains { part in
            part.as(StringLiteralExprSyntax.self).map { isStandaloneQuoteLiteral($0) } ?? false
        }
    }

    private static func isMixedAddChain(_ parts: [ExprSyntax]) -> Bool {
        parts.contains { $0.as(StringLiteralExprSyntax.self) == nil }
    }

    private static func operandsAreOnePerLine(_ parts: [ExprSyntax], anchor: SyntaxProtocol) -> Bool {
        let tree = anchor.root.as(SourceFileSyntax.self) ?? SourceFileSyntax(statements: [])
        let converter = SourceLocationConverter(fileName: "", tree: tree)
        var lastLine = -1
        for part in parts {
            let line = part.startLocation(converter: converter).line
            if line == lastLine { return false }
            lastLine = line
        }
        return true
    }

    private static func hasPartialTupleWraps(_ parts: [ExprSyntax]) -> Bool {
        parts.contains { part in
            guard let tuple = part.as(TupleExprSyntax.self),
                  tuple.elements.count == 1,
                  let inner = tuple.elements.first?.expression
            else { return false }
            return flattenAddChainExprs(inner) != nil
        }
    }

    private static func reflowAddChainIfNeeded(_ expr: ExprSyntax, anchor: SyntaxProtocol) -> ExprSyntax? {
        guard let parts = flattenAddChainExprs(expr),
              parts.count > 1,
              containsStandaloneQuoteLiteral(in: parts)
        else {
            return nil
        }
        let mixed = isMixedAddChain(parts)
        let isolated = quoteLiteralsAreLineIsolated(expr, anchor: anchor)
        let onePerLine = operandsAreOnePerLine(parts, anchor: anchor)
        let partialTuples = hasPartialTupleWraps(parts)

        if mixed {
            guard partialTuples || !isolated || !onePerLine else { return nil }
            let indent = continuationIndent(for: anchor)
            return makeMultilineAddExpr(parts, continuationIndent: indent)
        }

        guard !isolated || !onePerLine else { return nil }
        let indent = continuationIndent(for: anchor)
        if let literals = flattenAddChain(expr) {
            let stringParts = literals.compactMap(\.representedLiteralValue)
            if stringParts.count == literals.count {
                return makeConcatExpr(stringParts, continuationIndent: indent)
            }
        }
        return nil
    }

    private static func quoteLiteralsAreLineIsolated(_ expr: ExprSyntax, anchor: SyntaxProtocol) -> Bool {
        let tree = anchor.root.as(SourceFileSyntax.self) ?? SourceFileSyntax(statements: [])
        let converter = SourceLocationConverter(fileName: "", tree: tree)
        let lines = tree.description.components(separatedBy: "\n")
        guard let parts = flattenAddChainExprs(expr) else { return true }
        for part in parts {
            guard let literal = part.as(StringLiteralExprSyntax.self),
                  isStandaloneQuoteLiteral(literal)
            else { continue }
            let location = literal.startLocation(converter: converter)
            let line = lines[max(0, min(location.line - 1, lines.count - 1))]
            if countStringLiterals(on: line) > 1 {
                return false
            }
        }
        return true
    }

    private static func countStringLiterals(on line: String) -> Int {
        var count = 0
        var index = line.startIndex
        while index < line.endIndex {
            guard line[index] == "\"" else {
                index = line.index(after: index)
                continue
            }
            count += 1
            index = line.index(after: index)
            while index < line.endIndex {
                if line[index] == "\\" {
                    index = line.index(index, offsetBy: 2, limitedBy: line.endIndex) ?? line.endIndex
                    continue
                }
                if line[index] == "\"" {
                    index = line.index(after: index)
                    break
                }
                index = line.index(after: index)
            }
        }
        return count
    }

    private static func continuationIndent(for node: SyntaxProtocol) -> String {
        let tree = node.root.as(SourceFileSyntax.self) ?? SourceFileSyntax(statements: [])
        let converter = SourceLocationConverter(fileName: "", tree: tree)
        let location = node.startLocation(converter: converter)
        let lines = tree.description.components(separatedBy: "\n")
        let line = lines[max(0, min(location.line - 1, lines.count - 1))]
        return String(line.prefix(while: { $0 == " " || $0 == "\t" }))
    }

    private static func swiftQuotedSource(for value: String) -> String {
        var out = "\""
        for ch in value {
            switch ch {
            case "\\":
                out += "\\\\"
            case "\"":
                out += "\\\""
            case "\n":
                out += "\\n"
            case "\r":
                out += "\\r"
            case "\t":
                out += "\\t"
            default:
                out.append(ch)
            }
        }
        out += "\""
        return out
    }

    /// 是否仍存在与 `\"` 混在同一 literal 内的字符串。
    static func embeddedQuoteLiterals(in source: String) -> [String] {
        let tree = Parser.parse(source: source)
        final class Visitor: SyntaxVisitor {
            var offenders: [String] = []

            override func visit(_ node: StringLiteralExprSyntax) -> SyntaxVisitorContinueKind {
                guard !KoStringEscapedQuoteSplitter.isRawOrMultiline(node),
                      !KoStringEscapedQuoteSplitter.isBackslashOnlyLiteral(node),
                      KoStringEscapedQuoteSplitter.needsSplit(node)
                else {
                    return .skipChildren
                }
                offenders.append(node.description)
                return .skipChildren
            }
        }
        let visitor = Visitor(viewMode: .sourceAccurate)
        visitor.walk(tree)
        return visitor.offenders
    }

    private final class Rewriter: SyntaxRewriter {
        override func visit(_ node: InfixOperatorExprSyntax) -> ExprSyntax {
            let visitedExpr = super.visit(node)
            if let reflowed = KoStringEscapedQuoteSplitter.reflowAddChainIfNeeded(visitedExpr, anchor: node) {
                return reflowed
            }
            return visitedExpr
        }

        override func visit(_ node: SequenceExprSyntax) -> ExprSyntax {
            let visitedExpr = super.visit(node)
            if let reflowed = KoStringEscapedQuoteSplitter.reflowAddChainIfNeeded(visitedExpr, anchor: node) {
                return reflowed
            }
            return visitedExpr
        }

        override func visit(_ node: StringLiteralExprSyntax) -> ExprSyntax {
            guard !KoStringEscapedQuoteSplitter.isRawOrMultiline(node),
                  !KoStringEscapedQuoteSplitter.isBackslashOnlyLiteral(node),
                  let content = KoStringEscapedQuoteSplitter.decodedContent(of: node),
                  KoStringEscapedQuoteSplitter.needsSplit(node)
            else {
                return super.visit(node)
            }
            let parts = KoStringEscapedQuoteSplitter.splitParts(content)
            guard parts.count > 1 else { return super.visit(node) }
            let indent = KoStringEscapedQuoteSplitter.continuationIndent(for: node)
            return KoStringEscapedQuoteSplitter.makeConcatExpr(parts, continuationIndent: indent)
        }
    }
}
