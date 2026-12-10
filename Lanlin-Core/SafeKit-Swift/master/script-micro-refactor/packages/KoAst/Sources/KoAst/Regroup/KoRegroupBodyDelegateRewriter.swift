import SwiftSyntax

/// 搬迁方法体内的 delegate / observer 改写（与 `KoRegroupDelegateAssignRewriter` 共享规则）。
final class KoRegroupBodyDelegateRewriter: KoSyntaxRewriterBase {
    private let delegateByProtocol: [String: String]
    private let methodRouting: [String: KoRegroupMethodRoute]
    private let callSiteCatalog: KoCallSitePlanCatalog

    init(
        sourceFile: KoSourceFile,
        delegateByProtocol: [String: String],
        methodRouting: [String: KoRegroupMethodRoute] = [:],
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) {
        self.delegateByProtocol = delegateByProtocol
        self.methodRouting = methodRouting
        self.callSiteCatalog = callSiteCatalog
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: InfixOperatorExprSyntax) -> ExprSyntax {
        if let rewritten = KoRegroupDelegateSyntaxRules.rewriteAssignment(
            node,
            delegateByProtocol: delegateByProtocol,
            sourceText: sourceFile.text
        ) {
            return super.visit(rewritten)
        }
        return super.visit(node)
    }

    override func visit(_ node: SequenceExprSyntax) -> ExprSyntax {
        if let rewritten = KoRegroupDelegateSyntaxRules.rewriteSequenceAssignment(
            node,
            delegateByProtocol: delegateByProtocol,
            sourceText: sourceFile.text
        ) {
            return super.visit(rewritten)
        }
        return super.visit(node)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        if let rewritten = KoRegroupDelegateSyntaxRules.rewriteObserverCalls(
            node,
            delegateByProtocol: delegateByProtocol,
            methodRouting: methodRouting,
            callSiteCatalog: callSiteCatalog
        ) {
            return ExprSyntax(rewritten)
        }
        return super.visit(node)
    }
}
