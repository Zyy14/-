import SwiftParser
import SwiftSyntax

/// Rewrites `ko_fooImpl(...)` inside a public `ko_foo` so only pre-transform parameters are forwarded.
final class KoParamImplForwardRewriter: SyntaxRewriter {
    private let implName: String
    private let forwardParams: [KoParamSpec]

    init(implName: String, forwardParams: [KoParamSpec]) {
        self.implName = implName
        self.forwardParams = forwardParams.filter { !$0.isTrailingClosureParam }
        super.init(viewMode: .sourceAccurate)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        guard let methodName = KoParamCallMatcher.methodName(from: node.calledExpression),
              methodName == implName
        else {
            return super.visit(node)
        }

        var explicitArgs: [LabeledExprSyntax] = []
        for spec in forwardParams {
            explicitArgs.append(
                KoParamSyntaxFactory.makeCallArgument(
                    for: spec,
                    expression: KoParamSyntaxFactory.referenceExpr(spec.name)
                )
            )
        }

        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }

        var result = node.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if explicitArgs.isEmpty {
            result = result.with(\.leftParen, nil).with(\.rightParen, nil)
        } else if result.leftParen == nil {
            result = result.with(\.leftParen, .leftParenToken())
            result = result.with(\.rightParen, .rightParenToken())
        }
        result = result.with(\.trailingClosure, node.trailingClosure)
        return ExprSyntax(result)
    }
}
