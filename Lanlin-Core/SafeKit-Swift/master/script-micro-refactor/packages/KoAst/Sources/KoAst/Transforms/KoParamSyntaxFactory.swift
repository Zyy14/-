import SwiftParser
import SwiftSyntax

enum KoParamSyntaxFactory {
    static func makeParameterList(_ params: [KoParamSpec]) -> FunctionParameterListSyntax {
        var items: [FunctionParameterSyntax] = params.map { makeParameter($0) }
        if items.count > 1 {
            for index in 0..<(items.count - 1) {
                items[index] = items[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        return FunctionParameterListSyntax(items)
    }

    static func makeParameter(_ spec: KoParamSpec) -> FunctionParameterSyntax {
        let firstName: TokenSyntax = spec.isUnlabeled
            ? .wildcardToken()
            : labelToken(spec.label)

        let secondName: TokenSyntax? = {
            if spec.isUnlabeled {
                return nameToken(spec.name, leadingTrivia: .space)
            }
            if spec.label == spec.name { return nil }
            return nameToken(spec.name, leadingTrivia: .space)
        }()

        var param = FunctionParameterSyntax(
            firstName: firstName,
            secondName: secondName,
            colon: .colonToken(leadingTrivia: .space, trailingTrivia: .space),
            type: parseType(spec.typeText)
        )

        if let defaultValue = spec.defaultValue, !spec.isSynthetic {
            param = param.with(
                \.defaultValue,
                InitializerClauseSyntax(
                    equal: .equalToken(leadingTrivia: .spaces(1), trailingTrivia: .spaces(1)),
                    value: parseExpr(defaultValue)
                )
            )
        }

        return param
    }

    static func makeCallArgument(for spec: KoParamSpec, expression: ExprSyntax) -> LabeledExprSyntax {
        let expr = spec.isInout ? inoutExpression(expression) : expression
        if spec.isUnlabeled {
            return LabeledExprSyntax(expression: expr)
        }
        return LabeledExprSyntax(
            label: labelToken(spec.label),
            colon: .colonToken(trailingTrivia: .space),
            expression: expr
        )
    }

    static func inoutExpression(_ expression: ExprSyntax) -> ExprSyntax {
        if expression.is(InOutExprSyntax.self) { return expression }
        return ExprSyntax(InOutExprSyntax(expression: expression))
    }

    static func inoutReferenceExpr(_ name: String) -> ExprSyntax {
        inoutExpression(referenceExpr(name))
    }

    private static func labelToken(_ label: String) -> TokenSyntax {
        nameToken(label)
    }

    private static func nameToken(_ name: String, leadingTrivia: Trivia = []) -> TokenSyntax {
        if KoParamNamePool.needsBackticks(name) {
            return .identifier("`\(name)`", leadingTrivia: leadingTrivia)
        }
        return .identifier(name, leadingTrivia: leadingTrivia)
    }

    private static func parseType(_ text: String) -> TypeSyntax {
        let source = "func _(_ x: \(text)) {}"
        let tree = Parser.parse(source: source)
        guard
            let funcDecl = tree.statements.first?.item.as(FunctionDeclSyntax.self),
            let firstParam = funcDecl.signature.parameterClause.parameters.first
        else {
            return TypeSyntax(IdentifierTypeSyntax(name: .identifier("Int")))
        }
        return firstParam.type
    }

    /// 方法体内的参数引用（标识符），避免 `parseExpr` 对关键字/特殊名走 Parser 崩溃。
    static func referenceExpr(_ name: String) -> ExprSyntax {
        ExprSyntax(DeclReferenceExprSyntax(baseName: nameToken(name)))
    }

    static func parseExpr(_ text: String) -> ExprSyntax {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            return ExprSyntax(IntegerLiteralExprSyntax(literal: .integerLiteral("0")))
        }
        switch trimmed {
        case "true":
            return ExprSyntax(BooleanLiteralExprSyntax(literal: .keyword(.true)))
        case "false":
            return ExprSyntax(BooleanLiteralExprSyntax(literal: .keyword(.false)))
        case "nil":
            return ExprSyntax(NilLiteralExprSyntax())
        default:
            break
        }
        if trimmed.allSatisfy(\.isNumber) || (trimmed.hasPrefix("-") && trimmed.dropFirst().allSatisfy(\.isNumber)) {
            return ExprSyntax(IntegerLiteralExprSyntax(literal: .integerLiteral(trimmed)))
        }
        if trimmed.hasPrefix("&"), trimmed.dropFirst().allSatisfy({ $0.isLetter || $0 == "_" || $0.isNumber }) {
            return inoutReferenceExpr(String(trimmed.dropFirst()))
        }
        if trimmed.allSatisfy({ $0.isLetter || $0 == "_" || $0.isNumber }) {
            return referenceExpr(trimmed)
        }
        let tree = Parser.parse(source: trimmed)
        if let expr = tree.statements.first?.item.as(ExprSyntax.self) {
            return expr
        }
        if let expr = Parser.parse(source: "(\(trimmed))").statements.first?.item.as(ExprSyntax.self) {
            return expr
        }
        return referenceExpr(trimmed)
    }

    /// 写回调用点实参；无实参且无 trailing closure 时保留 `foo()`，避免变成成员访问 `foo`。
    static func applyCallArguments(
        to call: FunctionCallExprSyntax,
        explicitArgs: [LabeledExprSyntax],
        trailingClosure: ClosureExprSyntax?,
        preserveAdditionalTrailingClosuresFrom callForExtras: FunctionCallExprSyntax? = nil
    ) -> FunctionCallExprSyntax {
        var result = call.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if explicitArgs.isEmpty {
            if trailingClosure != nil {
                result = result.with(\.leftParen, nil).with(\.rightParen, nil)
            } else if result.leftParen == nil {
                result = result.with(\.leftParen, .leftParenToken())
                result = result.with(\.rightParen, .rightParenToken())
            }
        } else if result.leftParen == nil {
            result = result.with(\.leftParen, .leftParenToken())
            result = result.with(\.rightParen, .rightParenToken())
        }
        result = result.with(\.trailingClosure, trailingClosure)
        if let extras = callForExtras, !extras.additionalTrailingClosures.isEmpty {
            result = result.with(\.additionalTrailingClosures, extras.additionalTrailingClosures)
        }
        return result
    }
}
