import SwiftSyntax

/// V2：按声明形参列表从语法树调用点生成 `LabeledExprListSyntax`，禁止 `_`/占位字面量当实参。
enum KoArgumentMapper {
    struct Failure: Equatable {
        let methodName: String
        let paramName: String
        let reason: String
    }

    enum Outcome {
        case unchanged
        case rewritten(FunctionCallExprSyntax)
        case failed([Failure])
    }

    /// `syncSignature` 模式下的调用点同步（regroup / sync-calls 主路径）。
    static func mapSyncCall(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Outcome {
        guard plan.mode == .syncSignature else {
            return .unchanged
        }
        if KoParamCallRewriteGuard.isCompleteParameterForward(call, plan: plan) {
            return .unchanged
        }
        if !KoParamCallArgumentBuilder.callNeedsSync(call, plan: plan) {
            let regular = plan.params.filter { !$0.isTrailingClosureParam }
            let filled = call.arguments.count + (call.trailingClosure != nil ? 1 : 0)
            if filled >= regular.count {
                return .unchanged
            }
        }

        let labelRemap = KoParamCallArgumentBuilder.deriveLabelRemap(
            originalParams: plan.originalParams,
            currentParams: plan.params
        )
        let bindings = KoParamCallMatcher.bindings(
            from: call,
            declarationParams: plan.params,
            trailingClosure: call.trailingClosure
        )

        var failures: [Failure] = []
        var explicitArgs: [LabeledExprSyntax] = []
        var trailingClosure: ClosureExprSyntax? = call.trailingClosure

        for spec in plan.params {
            if spec.isTrailingClosureParam {
                if let trailing = trailingClosure {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: ExprSyntax(trailing)
                        )
                    )
                    trailingClosure = nil
                    continue
                }
                if let bound = bindings[spec.name] {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(for: spec, expression: bound)
                    )
                    continue
                }
                if isOptionalClosure(spec) {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: KoParamSyntaxFactory.parseExpr("nil")
                        )
                    )
                    continue
                }
                if let synthesized = synthesizedClosureExpression(spec: spec, bindings: bindings) {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: ExprSyntax(synthesized)
                        )
                    )
                    continue
                }
                failures.append(
                    Failure(
                        methodName: plan.methodName,
                        paramName: spec.name,
                        reason: "missing closure argument"
                    )
                )
                continue
            }

            switch resolveRegularArgument(
                spec: spec,
                call: call,
                bindings: bindings,
                labelRemap: labelRemap,
                plan: plan
            ) {
            case .some(let expr):
                explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
            case .none:
                failures.append(
                    Failure(
                        methodName: plan.methodName,
                        paramName: spec.name,
                        reason: "no expression for parameter"
                    )
                )
            }
        }

        if !failures.isEmpty {
            return .failed(failures)
        }

        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }

        return .rewritten(
            KoParamSyntaxFactory.applyCallArguments(
                to: call,
                explicitArgs: explicitArgs,
                trailingClosure: trailingClosure,
                preserveAdditionalTrailingClosuresFrom: call
            )
        )
    }

    /// 非 sync 模式仍走既有 builder（augment / wrap）。
    static func mapLegacyCall(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        guard !KoAstConfig.shared.callSiteV2.disableLegacyCallFallback else {
            return call
        }
        return KoParamCallArgumentBuilder.rewriteCall(call, plan: plan)
    }

    /// 按规划期记录的 `argumentMapping` 改写调用点（augment / rename / shuffle / wrap）。
    static func mapMappedCall(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        mapping: KoParamArgumentMapping
    ) -> Outcome {
        switch mapping.kind {
        case .rename:
            return mapRenameMappedCall(call, plan: plan, mapping: mapping, shuffle: false)
        case .shuffle:
            return mapRenameMappedCall(call, plan: plan, mapping: mapping, shuffle: true)
        case .wrap:
            return mapWrapMappedCall(call, plan: plan)
        case .augment, .syncSignature, .newWrapper:
            return mapForwardedMappedCall(call, plan: plan, mapping: mapping)
        }
    }

    /// rename / shuffle / augment：绑定 `originalParams` 后严格按 `mapping` 表输出。
    private static func mapRenameMappedCall(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        mapping: KoParamArgumentMapping,
        shuffle: Bool
    ) -> Outcome {
        _ = shuffle
        return buildMappedCallFromTable(call, plan: plan, mapping: mapping)
    }

    /// wrap：bundle 聚合走 `rewriteCall`（与声明改写同一套 unwrap 规划）。
    private static func mapWrapMappedCall(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Outcome {
        let rewritten = KoParamCallArgumentBuilder.rewriteCall(call, plan: plan)
        if rewritten != call {
            return .rewritten(rewritten)
        }
        return .unchanged
    }

    /// augment / syncSignature / newWrapper：按 `actions` 表 forward / synthetic / bundle。
    private static func mapForwardedMappedCall(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        mapping: KoParamArgumentMapping
    ) -> Outcome {
        buildMappedCallFromTable(call, plan: plan, mapping: mapping)
    }

    /// 规划期 `argumentMapping` 驱动：先绑 `originalParams`，再按 `outputOrder` + `actions` 生成实参列表。
    private static func buildMappedCallFromTable(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        mapping: KoParamArgumentMapping
    ) -> Outcome {
        let bindings = KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: plan.originalParams,
            plan: plan,
            labelRemap: mapping.labelRemap
        )
        var explicitArgs: [LabeledExprSyntax] = []
        var trailingClosure: ClosureExprSyntax? = call.trailingClosure
        var failures: [Failure] = []

        for paramName in mapping.outputOrder {
            guard let spec = plan.params.first(where: { $0.name == paramName }) else { continue }
            guard let action = mapping.actions[paramName] else { continue }

            if KoParamCallArgumentBuilder.isClosureLikeParam(spec) {
                if let bound = bindings[spec.name]?.as(ClosureExprSyntax.self) {
                    trailingClosure = bound
                    continue
                }
                if let bound = bindings[spec.name] {
                    explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: bound))
                    continue
                }
                if let trailing = trailingClosure {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(for: spec, expression: ExprSyntax(trailing))
                    )
                    trailingClosure = nil
                    continue
                }
                if case .forward(_, let optionalAtCallSite) = action, optionalAtCallSite {
                    continue
                }
                failures.append(
                    Failure(methodName: plan.methodName, paramName: spec.name, reason: "missing closure argument")
                )
                continue
            }

            let expr: ExprSyntax?
            switch action {
            case .forward(let originalName, _):
                expr = KoParamCallArgumentBuilder.resolveForwardedArgument(
                    originalName: originalName,
                    targetSpec: spec,
                    call: call,
                    plan: plan,
                    labelRemap: mapping.labelRemap,
                    bound: bindings[originalName]
                )
            case .syntheticLiteral(let text):
                expr = KoParamSyntaxFactory.parseExpr(text)
            case .bundle(let sources, let kind):
                let sourceParams = plan.wrappedSourceParams.filter { sources.contains($0.name) && !$0.isClosure }
                let sourceBindings = KoParamCallArgumentBuilder.bundleSourceBindings(
                    from: call,
                    sourceParams: sourceParams,
                    plan: plan
                )
                expr = KoParamWrapPlanner.wrapCallExpression(
                    bindings: sourceBindings,
                    sourceParams: sourceParams,
                    kind: kind
                )
            }

            guard let expr else {
                switch action {
                case .forward(_, let optionalAtCallSite):
                    if optionalAtCallSite {
                        continue
                    }
                    failures.append(
                        Failure(
                            methodName: plan.methodName,
                            paramName: spec.name,
                            reason: "missing forwarded argument"
                        )
                    )
                case .syntheticLiteral:
                    failures.append(
                        Failure(methodName: plan.methodName, paramName: spec.name, reason: "invalid synthetic literal")
                    )
                case .bundle:
                    failures.append(
                        Failure(methodName: plan.methodName, paramName: spec.name, reason: "incomplete bundle sources")
                    )
                }
                continue
            }
            explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
        }

        if !failures.isEmpty {
            return .failed(failures)
        }
        let rewritten = finishCall(call, explicitArgs: explicitArgs, trailingClosure: trailingClosure)
        if rewritten == call {
            return .unchanged
        }
        return .rewritten(rewritten)
    }

    private static func finishCall(
        _ call: FunctionCallExprSyntax,
        explicitArgs: [LabeledExprSyntax],
        trailingClosure: ClosureExprSyntax?
    ) -> FunctionCallExprSyntax {
        var args = explicitArgs
        if args.count > 1 {
            for index in 0..<(args.count - 1) {
                args[index] = args[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        return KoParamSyntaxFactory.applyCallArguments(
            to: call,
            explicitArgs: args,
            trailingClosure: trailingClosure,
            preserveAdditionalTrailingClosuresFrom: call
        )
    }

    // MARK: - Resolution

    private static func resolveRegularArgument(
        spec: KoParamSpec,
        call: FunctionCallExprSyntax,
        bindings: [String: ExprSyntax],
        labelRemap: [String: String],
        plan: KoParamTransformPlan
    ) -> ExprSyntax? {
        if let arg = call.arguments.first(where: { argument in
            guard let label = argument.label?.text else { return spec.label == "_" }
            return KoParamCallArgumentBuilder.matchesCallLabel(label, param: spec, labelRemap: labelRemap)
        }) {
            let raw = ExprSyntax(arg.expression)
            if isAcceptableExpression(raw, for: spec, methodName: plan.methodName, call: call) {
                return raw
            }
        }

        if let bound = bindings[spec.name], isAcceptableExpression(bound, for: spec, methodName: plan.methodName, call: call) {
            return bound
        }

        if spec.isSynthetic {
            if let text = spec.defaultValue, text != "nil" {
                let expr = KoParamSyntaxFactory.parseExpr(text)
                if isAcceptableExpression(expr, for: spec, methodName: plan.methodName, call: call) { return expr }
            }
            let text = KoParamLiteralDefaults.literalForCallFill(forTypeText: spec.typeText)
            let expr = KoParamSyntaxFactory.parseExpr(text)
            if isAcceptableExpression(expr, for: spec, methodName: plan.methodName, call: call) { return expr }
        }

        if let text = spec.defaultValue, !spec.isSynthetic, text != "nil" {
            let expr = KoParamSyntaxFactory.parseExpr(text)
            if isAcceptableExpression(expr, for: spec, methodName: plan.methodName, call: call) { return expr }
        }

        if KoStorageCallLiteralPolicy.isStorageValueParameter(
            methodName: plan.methodName,
            spec: spec,
            declarationParams: plan.params
        ) {
            let expr = KoStorageCallLiteralPolicy.generatedExpression(for: spec)
            if isAcceptableExpression(expr, for: spec, methodName: plan.methodName, call: call) {
                return expr
            }
        }

        if KoStorageCallLiteralPolicy.isStoragePaddingParameter(
            methodName: plan.methodName,
            spec: spec,
            declarationParams: plan.params
        ) {
            if let text = spec.defaultValue, text != "nil" {
                return KoParamSyntaxFactory.parseExpr(text)
            }
            return KoStorageCallLiteralPolicy.generatedExpression(for: spec)
        }

        if !isParamReferencedInCall(
            spec: spec,
            call: call,
            bindings: bindings,
            labelRemap: labelRemap,
            methodName: plan.methodName
        ) {
            if let text = spec.defaultValue, text != "nil" {
                return KoParamSyntaxFactory.parseExpr(text)
            }
            let text = KoParamLiteralDefaults.literalForCallFill(
                forTypeText: spec.typeText,
                seed: catalogFillSeed(methodName: plan.methodName, paramName: spec.name)
            )
            return KoParamSyntaxFactory.parseExpr(text)
        }

        return nil
    }

    private static func isParamReferencedInCall(
        spec: KoParamSpec,
        call: FunctionCallExprSyntax,
        bindings: [String: ExprSyntax],
        labelRemap: [String: String],
        methodName: String
    ) -> Bool {
        if let arg = call.arguments.first(where: { argument in
            guard let label = argument.label?.text else { return spec.label == "_" }
            return KoParamCallArgumentBuilder.matchesCallLabel(label, param: spec, labelRemap: labelRemap)
        }) {
            return isAcceptableExpression(ExprSyntax(arg.expression), for: spec, methodName: methodName, call: call)
        }
        if let bound = bindings[spec.name] {
            return isAcceptableExpression(bound, for: spec, methodName: methodName, call: call)
        }
        return false
    }

    private static func catalogFillSeed(methodName: String, paramName: String) -> UInt64 {
        var hash: UInt64 = 0xCBF2_9CE4_8422_2325
        for byte in (methodName + "|" + paramName).utf8 {
            hash ^= UInt64(byte)
            hash &*= 0x0000_0100_0000_01B3
        }
        return hash
    }

    /// 拒绝把占位符、`_`、与形参类型明显不符的字面量当作有效实参。
    static func isAcceptableExpression(
        _ expr: ExprSyntax,
        for spec: KoParamSpec,
        methodName: String = "",
        call: FunctionCallExprSyntax? = nil
    ) -> Bool {
        if expr.as(NilLiteralExprSyntax.self) != nil,
           KoStorageCallLiteralPolicy.isStorageMethod(methodName)
        {
            return false
        }
        if expr.as(InOutExprSyntax.self) != nil {
            return spec.isInout || spec.typeText.contains("inout")
        }
        if let ref = expr.as(DeclReferenceExprSyntax.self) {
            let id = ref.baseName.text
            if id == "_" { return false }
        }
        if let lit = expr.as(StringLiteralExprSyntax.self) {
            let text = lit.segments.description
                .replacingOccurrences(of: "\"", with: "")
                .trimmingCharacters(in: .whitespaces)
            if text.count <= 3,
               spec.typeText.contains("String"),
               spec.name != "script",
               spec.label != "animation",
               !KoStorageCallLiteralPolicy.isStorageSyncMethod(methodName)
            {
                return false
            }
        }
        if let intLit = expr.as(IntegerLiteralExprSyntax.self)?.literal.text,
           intLit == "3",
           spec.typeText.contains("Bool")
        {
            return false
        }
        if expr.as(NilLiteralExprSyntax.self) != nil {
            if !spec.typeText.hasSuffix("?") { return false }
            if KoStorageCallLiteralPolicy.isStorageMethod(methodName) { return false }
        }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
           spec.typeText.contains("Bool"),
           !["true", "false"].contains(id)
        {
            return false
        }
        if !KoParamCallArgumentBuilder.acceptsCallExpression(expr, for: spec, call: call) {
            return false
        }
        return true
    }

    private static func isOptionalClosure(_ spec: KoParamSpec) -> Bool {
        spec.isClosure && spec.typeText.hasSuffix("?")
    }

    private static func synthesizedClosureExpression(
        spec: KoParamSpec,
        bindings: [String: ExprSyntax]
    ) -> ClosureExprSyntax? {
        for name in [spec.name, "completion", "handler", "callback", "block"] {
            if let expr = bindings[name]?.as(ClosureExprSyntax.self) {
                return expr
            }
        }
        let text = spec.typeText.contains("inout") ? "{ m in }" : "{ _ in }"
        return KoParamSyntaxFactory.parseExpr(text).as(ClosureExprSyntax.self)
    }
}
