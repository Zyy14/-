import Foundation
import SwiftSyntax

/// param_use 模板行：`UserDefaults` → `ko_get`/`ko_set`（AST，替代 `KoParamUseStorageChannel` 正则）。
enum KoParamUseKoStorageSyntaxApplier {
    static func apply(lines: [String], receiver: String) -> [String] {
        lines.map { apply(line: $0, receiver: receiver) }
    }

    static func apply(line: String, receiver: String) -> String {
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        guard trimmed.contains("UserDefaults") else { return line }
        guard let item = KoRegroupSyntaxDeclParser.parseStatement(trimmed) else {
            return KoParamUseStorageChannel.applyRegexLegacy(line: line, receiver: receiver)
        }
        let rewriter = Rewriter(receiver: receiver)
        let rewritten = rewriter.visit(item)
        let text = rewritten.description.trimmingCharacters(in: .whitespacesAndNewlines)
        if line.hasPrefix(" ") || line.hasPrefix("\t") {
            let indent = String(line.prefix(while: { $0 == " " || $0 == "\t" }))
            return indent + text
        }
        return text
    }

    private final class Rewriter: SyntaxRewriter {
        private let callPrefix: String
        private let koGetSuffix: String

        init(receiver: String) {
            self.callPrefix = receiver.isEmpty ? "" : receiver + "."
            self.koGetSuffix = KoParamUseStorageChannel.koGetSyntheticSuffixForAST
            super.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
            guard isUserDefaultsStandard(node) else {
                return super.visit(node)
            }
            let method = userDefaultsMethod(node)
            switch method {
            case "removeObject":
                guard let key = forKeyArgument(in: node) else { return super.visit(node) }
                return koSet(key: key, value: "\"\"", fallback: node)
            case "set":
                guard let value = node.arguments.first?.expression,
                      let key = labeledArg(node, "forKey") ?? node.arguments.dropFirst().first?.expression
                else { return super.visit(node) }
                return koSet(key: key, value: value, fallback: node)
            case "string":
                guard let key = forKeyArgument(in: node) else { return super.visit(node) }
                return castKoGet(key: key, asType: "String", fallback: node)
            case "data":
                guard let key = forKeyArgument(in: node) else { return super.visit(node) }
                return castKoGet(key: key, asType: "Data", fallback: node)
            case "array":
                guard let key = forKeyArgument(in: node) else { return super.visit(node) }
                return castKoGet(key: key, asType: "[Any]", fallback: node)
            case "dictionary":
                guard let key = forKeyArgument(in: node) else { return super.visit(node) }
                return castKoGet(key: key, asType: "[String: Any]", fallback: node)
            case "object":
                guard let key = forKeyArgument(in: node) else { return super.visit(node) }
                return koGet(key: key, fallback: node)
            default:
                return super.visit(node)
            }
        }

        private func isUserDefaultsStandard(_ node: FunctionCallExprSyntax) -> Bool {
            guard let member = node.calledExpression.as(MemberAccessExprSyntax.self),
                  let base = member.base?.as(MemberAccessExprSyntax.self),
                  base.declName.baseName.text == "standard",
                  base.base?.as(DeclReferenceExprSyntax.self)?.baseName.text == "UserDefaults"
            else { return false }
            return true
        }

        private func userDefaultsMethod(_ node: FunctionCallExprSyntax) -> String {
            (node.calledExpression.as(MemberAccessExprSyntax.self)?.declName.baseName.text) ?? ""
        }

        private func forKeyArgument(in node: FunctionCallExprSyntax) -> ExprSyntax? {
            labeledArg(node, "forKey") ?? node.arguments.last?.expression
        }

        private func labeledArg(_ node: FunctionCallExprSyntax, _ label: String) -> ExprSyntax? {
            node.arguments.first { $0.label?.text == label }?.expression
        }

        private func koGet(key: ExprSyntax, fallback: FunctionCallExprSyntax) -> ExprSyntax {
            parseExpr("\(callPrefix)ko_get(\(key.trimmedDescription)\(koGetSuffix)") ?? ExprSyntax(super.visit(fallback))
        }

        private func castKoGet(key: ExprSyntax, asType: String, fallback: FunctionCallExprSyntax) -> ExprSyntax {
            parseExpr("(\(callPrefix)ko_get(\(key.trimmedDescription)\(koGetSuffix)) as? \(asType))")
                ?? ExprSyntax(super.visit(fallback))
        }

        private func koSet(key: ExprSyntax, value: String, fallback: FunctionCallExprSyntax) -> ExprSyntax {
            parseExpr("\(callPrefix)ko_set(\(key.trimmedDescription), \(value))") ?? ExprSyntax(super.visit(fallback))
        }

        private func koSet(key: ExprSyntax, value: ExprSyntax, fallback: FunctionCallExprSyntax) -> ExprSyntax {
            parseExpr("\(callPrefix)ko_set(\(key.trimmedDescription), \(value.trimmedDescription))")
                ?? ExprSyntax(super.visit(fallback))
        }

        private func parseExpr(_ text: String) -> ExprSyntax? {
            KoRegroupExprParser.parse(text)
        }
    }
}
