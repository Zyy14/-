import SwiftSyntax

/// 仅改写 `ko_*` 调用点（不改声明），供 `KoCallSiteSyncPass` 使用。
final class KoCallSiteFunctionCallRewriter: SyntaxRewriter {
    private let catalog: KoCallSitePlanCatalog
    init(catalog: KoCallSitePlanCatalog) {
        self.catalog = catalog
        super.init(viewMode: .sourceAccurate)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        guard let methodName = KoParamCallMatcher.methodName(from: node.calledExpression),
              KoParamCallRewriteGuard.mayRewrite(methodName: methodName, node: node),
              let plan = catalog.plan(for: node, methodName: methodName)
        else {
            return super.visit(node)
        }
        if plan.usesExplicitArgumentMapping, let mapping = plan.argumentMapping {
            switch KoArgumentMapper.mapMappedCall(node, plan: plan, mapping: mapping) {
            case .unchanged:
                return ExprSyntax(finalize(node, plan: plan))
            case .rewritten(let rewritten):
                return ExprSyntax(finalize(rewritten, plan: plan))
            case .failed:
                break
            }
        }
        if KoParamCallRewriteGuard.isCompleteParameterForward(node, plan: plan) {
            return ExprSyntax(finalize(node, plan: plan))
        }
        let regularCount = plan.params.filter { !$0.isClosure }.count
        let filledSlots = node.arguments.count + (node.trailingClosure != nil ? 1 : 0)
        let arityMismatch = filledSlots != regularCount
        guard KoParamCallArgumentBuilder.callNeedsSync(node, plan: plan)
            || filledSlots < regularCount
            || (arityMismatch && regularCount > 0)
        else {
            return ExprSyntax(finalize(node, plan: plan))
        }
        if plan.mode == .syncSignature {
            switch KoArgumentMapper.mapSyncCall(node, plan: plan) {
            case .unchanged:
                return ExprSyntax(finalize(node, plan: plan))
            case .rewritten(let rewritten):
                return ExprSyntax(finalize(rewritten, plan: plan))
            case .failed(let errs):
                if KoAstConfig.shared.callSiteV2.disableLegacyCallFallback
                    || KoAstConfig.shared.callSiteV2.failOnUnmappedCall
                {
                    return super.visit(node)
                }
                _ = errs
                return ExprSyntax(finalize(KoParamCallArgumentBuilder.rewriteCall(node, plan: plan), plan: plan))
            }
        }
        return ExprSyntax(finalize(KoParamCallArgumentBuilder.rewriteCall(node, plan: plan), plan: plan))
    }

    private func finalize(_ call: FunctionCallExprSyntax, plan: KoParamTransformPlan) -> FunctionCallExprSyntax {
        if plan.usesExplicitArgumentMapping { return call }
        return KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(call, plan: plan) ?? call
    }
}
