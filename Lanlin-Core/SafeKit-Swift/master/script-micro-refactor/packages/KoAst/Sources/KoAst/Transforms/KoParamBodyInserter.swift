import SwiftParser
import SwiftSyntax

enum KoParamBodyInserter {
    static func prepend(_ lines: [String], to body: CodeBlockSyntax?, returnType: TypeSyntax?) -> CodeBlockSyntax {
        let indent = bodyStatementIndent(from: body)
        let parsed = parseInsertBlock(lines, indent: indent)
        guard !parsed.isEmpty else {
            return body ?? CodeBlockSyntax(statements: CodeBlockItemListSyntax([]))
        }

        let merged: CodeBlockSyntax
        if let body, !body.statements.isEmpty {
            var original = Array(body.statements)
            if var first = original.first {
                // One blank line after the end marker, before original body.
                first = first.with(\.leadingTrivia, Trivia.newlines(1) + first.leadingTrivia)
                original[0] = first
            }
            merged = body.with(\.statements, CodeBlockItemListSyntax(parsed + original))
        } else if let body {
            merged = body.with(\.statements, CodeBlockItemListSyntax(parsed))
        } else {
            merged = CodeBlockSyntax(
                leftBrace: .leftBraceToken(),
                statements: CodeBlockItemListSyntax(parsed),
                rightBrace: .rightBraceToken()
            )
        }
        return ensureExplicitReturn(in: merged, returnType: returnType, indent: indent)
    }

    /// Match existing body statements (typically `\n        ` inside a type member).
    private static func bodyStatementIndent(from body: CodeBlockSyntax?) -> Trivia {
        if let body, let first = body.statements.first, !first.leadingTrivia.isEmpty {
            return first.leadingTrivia
        }
        return Trivia(pieces: [.newlines(1), .spaces(8)])
    }

    private static func indentPrefix(from indent: Trivia) -> String {
        indent.pieces.compactMap { piece in
            if case let .spaces(count) = piece { return String(repeating: " ", count: count) }
            return nil
        }.joined()
    }

    /// Parse marker comments and template lines as a real function body so `//` survives formatting.
    private static func parseInsertBlock(_ lines: [String], indent: Trivia) -> [CodeBlockItemSyntax] {
        guard !lines.isEmpty else { return [] }
        let prefix = indentPrefix(from: indent)
        var parseLines = lines
        let needsEndAnchor = parseLines.last.map(isCommentLine) ?? false
        if needsEndAnchor {
            parseLines.append("_ = 0")
        }

        let body = parseLines.map { "\(prefix)\($0)" }.joined(separator: "\n")
        let wrapped = "func _ko_param_use() {\n\(body)\n}"
        let tree = Parser.parse(source: wrapped)
        guard
            let funcDecl = tree.statements.first?.item.as(FunctionDeclSyntax.self),
            let statements = funcDecl.body?.statements
        else { return [] }

        var result = Array(statements)
        if needsEndAnchor, result.count >= 2 {
            let anchor = result.removeLast()
            let endMarkerTrivia = extractEndMarkerTrivia(from: anchor.leadingTrivia)
            let index = result.count - 1
            result[index] = result[index].with(\.trailingTrivia, endMarkerTrivia)
        }
        return result
    }

    /// Drop the dummy-statement indent after the end-marker comment line.
    private static func extractEndMarkerTrivia(from anchorLeading: Trivia) -> Trivia {
        var pieces = Array(anchorLeading.pieces)
        if case .spaces = pieces.last {
            pieces.removeLast()
        }
        if case .newlines = pieces.last {
            pieces.removeLast()
        }
        return Trivia(pieces: pieces)
    }

    private static func isCommentLine(_ line: String) -> Bool {
        line.trimmingCharacters(in: .whitespaces).hasPrefix("//")
    }

    /// Prepending use-statements turns a single-expression body into a block; restore `return`.
    private static func ensureExplicitReturn(
        in body: CodeBlockSyntax,
        returnType: TypeSyntax?,
        indent: Trivia
    ) -> CodeBlockSyntax {
        guard returnType != nil, let last = body.statements.last else { return body }
        if last.item.is(ReturnStmtSyntax.self) { return body }
        guard case let .expr(expr) = last.item else { return body }
        var items = Array(body.statements.dropLast())
        let returnStmt = CodeBlockItemSyntax(
            leadingTrivia: indent,
            item: .stmt(StmtSyntax(ReturnStmtSyntax(expression: expr)))
        )
        items.append(returnStmt)
        return body.with(\.statements, CodeBlockItemListSyntax(items))
    }

    static func parseStatement(_ source: String) -> CodeBlockItemSyntax? {
        parseInsertBlock([source], indent: Trivia(pieces: [.newlines(1), .spaces(8)])).first
    }
}
