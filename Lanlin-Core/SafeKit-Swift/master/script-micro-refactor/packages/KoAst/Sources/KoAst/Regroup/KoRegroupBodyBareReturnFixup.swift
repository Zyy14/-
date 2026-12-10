import Foundation
import SwiftSyntax

/// 搬迁方法体：void 风格 `return` 出现在有返回值签名时补默认表达式（如 `-> Bool` 的 `return false`）。
enum KoRegroupBodyBareReturnFixup {
    static func repair(body: String, returnTypeText: String?) -> String {
        guard let returnTypeText,
              let defaultExpr = defaultReturnExpression(for: returnTypeText)
        else { return body }

        let trimmed = body.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return trimmed }

        let wrapped = "func _ko_regroup_bare_return_fixup() -> \(returnTypeText) {\n\(trimmed)\n}"
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoRegroupBareReturnFixup.swift"),
            relativePath: "KoRegroupBareReturnFixup.swift",
            text: wrapped
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = BareReturnFixupRewriter(sourceFile: file, defaultExpr: defaultExpr)
        let rewritten = rewriter.visit(tree)
        guard let funcDecl = rewritten.statements.first?.item.as(FunctionDeclSyntax.self),
              let code = funcDecl.body
        else {
            return trimmed
        }
        return KoRegroupSyntaxEmitter.emitCodeBlockBody(code)
    }

    private static func defaultReturnExpression(for returnTypeText: String) -> ExprSyntax? {
        let normalized = returnTypeText
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .replacingOccurrences(of: " ", with: "")
        switch normalized {
        case "Bool":
            return ExprSyntax(BooleanLiteralExprSyntax(literal: .keyword(.false)))
        case "Int", "Int32", "Int64", "UInt", "UInt32", "UInt64":
            return ExprSyntax(IntegerLiteralExprSyntax(literal: .integerLiteral("0")))
        case "Double", "Float", "CGFloat":
            return KoParamSyntaxFactory.parseExpr("0")
        case "String":
            return KoParamSyntaxFactory.parseExpr("\"\"")
        default:
            if normalized.hasSuffix("?") {
                return ExprSyntax(NilLiteralExprSyntax())
            }
            return nil
        }
    }
}

private final class BareReturnFixupRewriter: KoSyntaxRewriterBase {
    private let defaultExpr: ExprSyntax
    private var closureDepth = 0
    /// 嵌套局部 `func` 仍为 void 时，不要用外层返回类型去填 bare `return`。
    private var nestedFunctionDepth = 0

    init(sourceFile: KoSourceFile, defaultExpr: ExprSyntax) {
        self.defaultExpr = defaultExpr
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: ClosureExprSyntax) -> ExprSyntax {
        closureDepth += 1
        let result = super.visit(node)
        closureDepth -= 1
        return result
    }

    override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
        // 外层是 `func _ko_regroup_bare_return_fixup()` 包装；其内部局部函数才算 nested。
        nestedFunctionDepth += 1
        let result = super.visit(node)
        nestedFunctionDepth -= 1
        return result
    }

    override func visit(_ node: ReturnStmtSyntax) -> StmtSyntax {
        // nestedFunctionDepth==1：仍在包装函数体内；>1：局部/嵌套函数。
        guard closureDepth == 0, nestedFunctionDepth <= 1, node.expression == nil else {
            return super.visit(node)
        }
        return super.visit(node.with(\.expression, defaultExpr))
    }
}
