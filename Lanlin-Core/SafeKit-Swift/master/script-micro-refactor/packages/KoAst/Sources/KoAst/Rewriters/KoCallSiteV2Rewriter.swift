import SwiftSyntax

/// V2 调用点改写：sync 走 `KoArgumentMapper`，其余模式保留 legacy builder。
final class KoCallSiteV2Rewriter: SyntaxRewriter {
    private let catalog: KoCallSitePlanCatalog
    private(set) var failures: [KoArgumentMapper.Failure] = []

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
                return super.visit(node)
            case .rewritten(let rewritten):
                return super.visit(rewritten)
            case .failed(let errs):
                failures.append(contentsOf: errs)
                if KoAstConfig.shared.callSiteV2.disableLegacyCallFallback
                    || KoAstConfig.shared.callSiteV2.failOnUnmappedCall
                {
                    return super.visit(node)
                }
                return super.visit(KoParamCallArgumentBuilder.rewriteCall(node, plan: plan))
            }
        }
        switch plan.mode {
        case .syncSignature:
            switch KoArgumentMapper.mapSyncCall(node, plan: plan) {
            case .unchanged:
                return super.visit(node)
            case .rewritten(let rewritten):
                return super.visit(rewritten)
            case .failed(let errs):
                failures.append(contentsOf: errs)
                if KoAstConfig.shared.callSiteV2.disableLegacyCallFallback
                    || KoAstConfig.shared.callSiteV2.failOnUnmappedCall
                {
                    return super.visit(node)
                }
                let fallback = KoParamCallArgumentBuilder.rewriteCall(node, plan: plan)
                return super.visit(fallback)
            }
        case .augment:
            if KoParamCallArgumentBuilder.isShuffleOnlyPlan(plan) {
                return super.visit(KoParamCallArgumentBuilder.rewriteShuffleCall(node, plan: plan))
            }
            if KoParamCallArgumentBuilder.shouldPreserveBindingsForShuffle(node, plan: plan) {
                return super.visit(KoParamCallArgumentBuilder.rewriteShuffleCall(node, plan: plan))
            }
            if KoParamCallArgumentBuilder.shouldPreserveBindingsForAugment(node, plan: plan) {
                return super.visit(KoParamCallArgumentBuilder.rewriteAugmentCall(node, plan: plan))
            }
            if !KoParamCallArgumentBuilder.isRenameOnlyPlan(plan),
               KoParamCallRewriteGuard.isCompleteParameterForward(node, plan: plan)
            {
                return super.visit(node)
            }
            if KoParamCallArgumentBuilder.isRenameOnlyPlan(plan) {
                return super.visit(KoParamCallArgumentBuilder.rewriteRenamedCall(node, plan: plan))
            }
            let regularCount = plan.params.callSiteRegularParams.count
            let filledSlots = node.arguments.count + (node.trailingClosure != nil ? 1 : 0)
            let arityMismatch = filledSlots != regularCount
            guard KoParamCallArgumentBuilder.callNeedsSync(node, plan: plan)
                || filledSlots < regularCount
                || (arityMismatch && regularCount > 0)
            else {
                return super.visit(node)
            }
            return super.visit(KoParamCallArgumentBuilder.rewriteCall(node, plan: plan))
        case .wrap:
            if KoParamCallRewriteGuard.isCompleteParameterForward(node, plan: plan) {
                return super.visit(node)
            }
            let regularCount = plan.params.callSiteRegularParams.count
            let filledSlots = node.arguments.count + (node.trailingClosure != nil ? 1 : 0)
            let arityMismatch = filledSlots != regularCount
            guard KoParamCallArgumentBuilder.callNeedsSync(node, plan: plan)
                || filledSlots < regularCount
                || (arityMismatch && regularCount > 0)
            else {
                return super.visit(node)
            }
            return super.visit(KoParamCallArgumentBuilder.rewriteCall(node, plan: plan))
        case .unchanged:
            break
        }

        if KoAstConfig.shared.callSiteV2.disableLegacyCallFallback {
            return super.visit(node)
        }
        if KoParamCallRewriteGuard.isCompleteParameterForward(node, plan: plan) {
            return super.visit(node)
        }
        let regularCount = plan.params.callSiteRegularParams.count
        let filledSlots = node.arguments.count + (node.trailingClosure != nil ? 1 : 0)
        guard KoParamCallArgumentBuilder.callNeedsSync(node, plan: plan) || filledSlots < regularCount else {
            return super.visit(node)
        }
        let rewritten = KoArgumentMapper.mapLegacyCall(node, plan: plan)
        return super.visit(rewritten)
    }
}
