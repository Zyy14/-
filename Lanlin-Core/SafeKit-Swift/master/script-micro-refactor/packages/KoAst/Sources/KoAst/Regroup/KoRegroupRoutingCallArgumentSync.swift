import Foundation
import SwiftSyntax

/// regroup 路由改写后：实参变量名与声明位序错位时（含 `&order` 与 `logUUid:` 混排），按名重排调用点。
enum KoRegroupRoutingCallArgumentSync {
    static func sync(
        source: String,
        fileName: String,
        catalog: KoCallSitePlanCatalog
    ) -> String {
        let trimmed = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !catalog.byName.isEmpty else { return source }
        let file = KoSourceFile(
            url: URL(fileURLWithPath: fileName),
            relativePath: fileName,
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = KoRegroupMisplacedCallArgumentRewriter(
            sourceFile: file,
            catalog: catalog
        )
        let rewritten = rewriter.visit(tree)
        guard let sourceFile = rewritten.as(SourceFileSyntax.self) else { return source }
        return KoRegroupSyntaxEmitter.emitSourceFile(sourceFile)
    }

    static func syncDirectory(_ directory: URL, catalog: KoCallSitePlanCatalog? = nil) throws -> Int {
        let resolvedCatalog = catalog ?? KoCallSitePlanCatalog.build(fromDirectory: directory)
        guard !resolvedCatalog.byName.isEmpty else { return 0 }
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter { $0.pathExtension == "swift" }
        var modified = 0
        for url in urls {
            let source = try String(contentsOf: url, encoding: .utf8)
            let updated = sync(
                source: source,
                fileName: url.lastPathComponent,
                catalog: resolvedCatalog
            )
            guard updated != source else { continue }
            try updated.write(to: url, atomically: true, encoding: .utf8)
            modified += 1
        }
        return modified
    }

    static func remapByVariableName(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax? {
        let regular = plan.params.filter { !$0.isClosure }
        guard !regular.isEmpty else { return nil }

        var nameToExpr: [String: ExprSyntax] = [:]
        for argument in call.arguments {
            if let label = argument.label?.text, label != "_" {
                if let spec = KoParamCallArgumentBuilder.resolveLabeledParam(label: label, in: regular) {
                    if nameToExpr[spec.name] != nil { return nil }
                    nameToExpr[spec.name] = ExprSyntax(argument.expression)
                    continue
                }
            }
            guard let name = variableName(from: argument.expression) else { return nil }
            if nameToExpr[name] != nil { return nil }
            nameToExpr[name] = ExprSyntax(argument.expression)
        }

        guard nameToExpr.count == regular.count else { return nil }
        guard regular.allSatisfy({ nameToExpr[$0.name] != nil }) else { return nil }

        var explicitArgs: [LabeledExprSyntax] = []
        for spec in plan.params {
            if spec.isClosure {
                if let trailing = call.trailingClosure {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: ExprSyntax(trailing)
                        )
                    )
                }
                continue
            }
            guard let expr = nameToExpr[spec.name] else { return nil }
            explicitArgs.append(
                KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr)
            )
        }

        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }

        return KoParamSyntaxFactory.applyCallArguments(
            to: call,
            explicitArgs: explicitArgs,
            trailingClosure: nil
        )
    }

    /// 仅重排 label 实参（保留前部 positional）；用于 `completion:` / `note:` 顺序错位且含字面量。
    static func remapByLabeledArgumentOrder(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax? {
        if planHasSyntheticCallFill(plan) { return nil }
        let regular = plan.params.filter { !$0.isClosure }
        guard call.arguments.count == regular.count, regular.count >= 2 else { return nil }

        var labeled: [String: ExprSyntax] = [:]
        var unlabeled: [ExprSyntax] = []
        for argument in call.arguments {
            if let label = argument.label?.text, label != "_" {
                labeled[label] = ExprSyntax(argument.expression)
            } else {
                unlabeled.append(ExprSyntax(argument.expression))
            }
        }

        let planUnlabeled = regular.filter { $0.isUnlabeled || $0.label == "_" }
        guard unlabeled.count == planUnlabeled.count else { return nil }

        var unlabeledIndex = 0
        var explicitArgs: [LabeledExprSyntax] = []
        for spec in plan.params {
            if spec.isClosure {
                if let trailing = call.trailingClosure {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: ExprSyntax(trailing)
                        )
                    )
                }
                continue
            }
            let expr: ExprSyntax?
            if spec.isUnlabeled || spec.label == "_" {
                expr = unlabeled[unlabeledIndex]
                unlabeledIndex += 1
            } else {
                let labelKey = spec.label == "_" ? spec.name : spec.label
                expr = labeled[labelKey] ?? labeled[spec.name]
            }
            guard let expr else { return nil }
            explicitArgs.append(
                KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr)
            )
        }

        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }

        return KoParamSyntaxFactory.applyCallArguments(
            to: call,
            explicitArgs: explicitArgs,
            trailingClosure: nil
        )
    }

    static func callHasMisplacedArguments(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        if callHasMisplacedArgumentsByName(call, plan: plan) { return true }
        return callHasMisplacedArgumentLabels(call, plan: plan)
    }

    static func callRegularArgumentCount(
        call: FunctionCallExprSyntax,
        params: [KoParamSpec]
    ) -> Int {
        KoParamCallArgumentBuilder.callRegularArgumentCount(call: call, params: params)
    }

    static func callHasTooFewArguments(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        let regular = plan.params.filter { !$0.isTrailingClosureParam }
        if !regular.isEmpty {
            let callRegularSlots = callRegularArgumentCount(call: call, params: plan.params)
            let hasAnyValue = !call.arguments.isEmpty || call.trailingClosure != nil
            if hasAnyValue, callRegularSlots < regular.count {
                return true
            }
            let requiredCount = regular.filter { spec in
                !KoParamArgumentMapping.isOptionalAtCallSite(
                    originalName: spec.name,
                    currentSpec: spec,
                    originalParams: plan.originalParams
                )
            }.count
            if callRegularSlots == 0, requiredCount > 0 {
                return true
            }
        }
        for spec in plan.params where spec.isTrailingClosureParam {
            if call.trailingClosure != nil { continue }
            let hasLabeled = call.arguments.contains { arg in
                guard let label = arg.label?.text else { return false }
                return KoParamCallArgumentBuilder.matchesCallLabel(label, param: spec)
            }
            if !hasLabeled { return true }
        }
        return false
    }

    static func callHasMisplacedArgumentLabels(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        let regular = plan.params.filter { !$0.isClosure }
        guard call.arguments.count == regular.count, regular.count >= 2 else { return false }
        var callLabels: [String] = []
        for (index, argument) in call.arguments.enumerated() {
            if let label = argument.label?.text {
                callLabels.append(label == "_" ? "" : label)
            } else if index < regular.count {
                callLabels.append(regular[index].label == "_" ? "" : regular[index].label)
            } else {
                return false
            }
        }
        let planLabels = regular.map { $0.label == "_" ? "" : $0.label }
        return callLabels != planLabels
    }

    static func callHasMisplacedArgumentsByName(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        let regular = plan.params.filter { !$0.isClosure }
        guard call.arguments.count == regular.count, regular.count >= 2 else { return false }
        for (index, argument) in call.arguments.enumerated() {
            let paramIndex: Int?
            if let label = argument.label?.text, label != "_" {
                if let spec = KoParamCallArgumentBuilder.resolveLabeledParam(
                    label: label,
                    in: regular
                ),
                   let index = regular.firstIndex(where: { $0.name == spec.name })
                {
                    paramIndex = index
                } else {
                    return false
                }
            } else if let name = variableName(from: argument.expression),
                      let spec = regular.firstIndex(where: { $0.name == name })
            {
                paramIndex = spec
            } else {
                return false
            }
            if paramIndex != index { return true }
        }
        return false
    }

    private static func variableName(from expression: ExprSyntax) -> String? {
        if let inoutExpr = expression.as(InOutExprSyntax.self) {
            return inoutExpr.expression.as(DeclReferenceExprSyntax.self)?.baseName.text
        }
        return expression.as(DeclReferenceExprSyntax.self)?.baseName.text
    }

    /// augment / syncSignature 含 synthetic 字面量补参时，禁止按 label 位序硬重排（会错绑 `stages[0]`→增参、`stages[1]`→原参）。
    private static func planHasSyntheticCallFill(_ plan: KoParamTransformPlan) -> Bool {
        if let mapping = plan.argumentMapping {
            return mapping.actions.values.contains {
                if case .syntheticLiteral = $0 { return true }
                return false
            }
        }
        let originalNames = Set(plan.originalParams.map(\.name))
        return plan.params.contains { !originalNames.contains($0.name) && !$0.isClosure }
    }
}

private final class KoRegroupMisplacedCallArgumentRewriter: KoSyntaxRewriterBase {
    private let catalog: KoCallSitePlanCatalog

    init(sourceFile: KoSourceFile, catalog: KoCallSitePlanCatalog) {
        self.catalog = catalog
        super.init(sourceFile: sourceFile)
    }

    private func finalizeCall(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(call, plan: plan) ?? call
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
            case .rewritten(let rewritten):
                return super.visit(rewritten)
            case .failed:
                let rewritten = finalizeCall(
                    KoParamCallArgumentBuilder.rewriteCall(node, plan: plan),
                    plan: plan
                )
                if rewritten != node {
                    return super.visit(rewritten)
                }
            case .unchanged:
                break
            }
        }

        if !supportsArgumentReorder(plan) {
            if case .wrap = plan.mode {
                return super.visit(finalizeCall(node, plan: plan))
            }
            if let patched = KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(node, plan: plan) {
                return super.visit(patched)
            }
            if KoParamCallArgumentBuilder.callNeedsSync(node, plan: plan) {
                return super.visit(
                    finalizeCall(KoParamCallArgumentBuilder.rewriteCall(node, plan: plan), plan: plan)
                )
            }
            return super.visit(node)
        }

        let regular = plan.params.filter { !$0.isClosure }
        let callRegularSlots = KoRegroupRoutingCallArgumentSync.callRegularArgumentCount(
            call: node,
            params: plan.params
        )
        if callRegularSlots > regular.count, !regular.isEmpty {
            let rebuilt = finalizeCall(
                KoParamCallArgumentBuilder.rewriteCall(node, plan: plan),
                plan: plan
            )
            return super.visit(rebuilt)
        }

        if KoRegroupRoutingCallArgumentSync.callHasTooFewArguments(node, plan: plan) {
            let rewritten = finalizeCall(
                KoParamCallArgumentBuilder.rewriteCall(node, plan: plan),
                plan: plan
            )
            return super.visit(rewritten)
        }

        guard KoRegroupRoutingCallArgumentSync.callHasMisplacedArguments(node, plan: plan) else {
            if let patched = KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(node, plan: plan) {
                return super.visit(patched)
            }
            if KoParamCallArgumentBuilder.callNeedsSync(node, plan: plan) {
                return super.visit(
                    finalizeCall(KoParamCallArgumentBuilder.rewriteCall(node, plan: plan), plan: plan)
                )
            }
            return super.visit(node)
        }
        let rewritten = KoRegroupRoutingCallArgumentSync.remapByVariableName(node, plan: plan)
            ?? (KoRegroupRoutingCallArgumentSync.callHasMisplacedArgumentLabels(node, plan: plan)
                ? KoRegroupRoutingCallArgumentSync.remapByLabeledArgumentOrder(node, plan: plan)
                : nil)
        guard let rewritten else {
            if let patched = KoParamCallArgumentBuilder.patchDictionaryBindingMismatches(node, plan: plan) {
                return super.visit(patched)
            }
            if KoParamCallArgumentBuilder.callNeedsSync(node, plan: plan) {
                return super.visit(
                    finalizeCall(KoParamCallArgumentBuilder.rewriteCall(node, plan: plan), plan: plan)
                )
            }
            return super.visit(node)
        }
        return super.visit(finalizeCall(rewritten, plan: plan))
    }

    private func supportsArgumentReorder(_ plan: KoParamTransformPlan) -> Bool {
        switch plan.mode {
        case .syncSignature, .augment:
            return true
        case .wrap, .unchanged:
            return false
        }
    }
}
