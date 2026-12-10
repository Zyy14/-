import Foundation
import SwiftParser
import SwiftSyntax

enum KoParamCallArgumentBuilder {
    static func normalizeExternalLabel(_ label: String) -> String {
        if label.hasPrefix("`"), label.hasSuffix("`"), label.count >= 2 {
            return String(label.dropFirst().dropLast())
        }
        return label
    }

    static func callRegularArgumentCount(
        call: FunctionCallExprSyntax,
        params: [KoParamSpec]
    ) -> Int {
        var count = 0
        for arg in call.arguments {
            if let label = arg.label?.text,
               let spec = params.first(where: { matchesCallLabel(label, param: $0) }),
               spec.isClosure
            {
                continue
            }
            count += 1
        }
        return count
    }

    private static func unwrapInOut(_ expr: ExprSyntax) -> ExprSyntax {
        if let inoutExpr = expr.as(InOutExprSyntax.self) {
            return ExprSyntax(inoutExpr.expression)
        }
        return expr
    }

    private static func missingArgExpression(
        for spec: KoParamSpec,
        methodName: String = "",
        declarationParams: [KoParamSpec] = []
    ) -> ExprSyntax? {
        if spec.isInout {
            return KoParamSyntaxFactory.inoutReferenceExpr(spec.name)
        }
        if KoStorageCallLiteralPolicy.isStorageValueParameter(
            methodName: methodName,
            spec: spec,
            declarationParams: declarationParams
        ) {
            return KoStorageCallLiteralPolicy.generatedExpression(for: spec)
        }
        let defaultText = spec.defaultValue.flatMap { $0 == "nil" ? nil : $0 }
        let text = defaultText
            ?? KoParamLiteralDefaults.literal(forTypeText: spec.typeText, permitNil: false)
            ?? KoParamLiteralDefaults.literal(forTypeText: spec.typeText)
        guard let text else { return nil }
        return KoParamSyntaxFactory.parseExpr(text)
    }

    private static func missingArgExpression(for spec: KoParamSpec, plan: KoParamTransformPlan) -> ExprSyntax? {
        missingArgExpression(
            for: spec,
            methodName: plan.methodName,
            declarationParams: plan.params
        )
    }

    static func rewriteCall(
        _ node: FunctionCallExprSyntax,
        originalParams: [KoParamSpec],
        publicParams: [KoParamSpec]
    ) -> FunctionCallExprSyntax {
        let plan = KoParamTransformPlan(
            methodName: "",
            originalParams: originalParams,
            params: publicParams,
            mode: .augment,
            isStatic: false,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: []
        )
        return rewriteCall(node, plan: plan)
    }

    static func mergedPublicParams(originalParams: [KoParamSpec], syntheticParams: [KoParamSpec]) -> [KoParamSpec] {
        let regular = originalParams.filter { !$0.isClosure }
        let closures = originalParams.filter(\.isClosure)
        return regular + syntheticParams + closures
    }

    private static func canAppendMissingArgsOnly(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        if callUsesLegacyExternalLabel(node, plan: plan) { return false }
        if callHasLabelTypeMismatch(node, plan: plan) { return false }
        if shouldRebuildCallByPosition(node, plan: plan) { return false }
        let bindings = KoParamCallMatcher.bindings(
            from: node,
            declarationParams: plan.params,
            trailingClosure: node.trailingClosure
        )
        if plan.params.contains(where: { spec in
            guard !spec.isClosure, spec.typeText.contains("Bool"),
                  let binding = bindings[spec.name]
            else { return false }
            return isSyntheticBoolLiteral(binding)
                && canRecoverBoolBinding(for: spec, from: node, originalParams: plan.originalParams)
        }) {
            return false
        }
        let missing = plan.params.filter { spec in
            !spec.isClosure && !paramIsSatisfied(spec, in: node, bindings: bindings)
        }
        guard !missing.isEmpty else { return false }
        return missing.allSatisfy { missingArgExpression(for: $0, plan: plan) != nil }
    }

    static func rewriteRenamedCall(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        rebuildLegacyLabelCall(node, plan: plan)
    }

    static func rewriteAugmentCall(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        rebuildAugmentOnlyCall(node, plan: plan)
    }

    static func rewriteShuffleCall(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        rebuildShuffleOnlyCall(node, plan: plan)
    }

    /// rename 阶段 plan：仅改 label、未增 synthetic 参数。
    static func isRenameOnlyPlan(_ plan: KoParamTransformPlan) -> Bool {
        guard case .augment = plan.mode else { return false }
        if plan.params.contains(where: \.isSynthetic) { return false }
        let orig = plan.originalParams.filter { !$0.isClosure }
        let cur = plan.params.filter { !$0.isClosure }
        return orig.count == cur.count
            && Set(orig.map(\.name)) == Set(cur.map(\.name))
    }

    /// augment 阶段 plan：仅插入 synthetic，原有形参 name/label 不变。
    static func isAugmentOnlyPlan(_ plan: KoParamTransformPlan) -> Bool {
        guard case .augment = plan.mode else { return false }
        guard plan.params.contains(where: \.isSynthetic) else { return false }
        let origRegular = plan.originalParams.filter { !$0.isClosure }
        let curOriginal = plan.params.filter { !$0.isClosure && !$0.isSynthetic }
        guard origRegular.count == curOriginal.count else { return false }
        for orig in origRegular {
            guard let cur = curOriginal.first(where: { $0.name == orig.name }) else { return false }
            if cur.label != orig.label { return false }
        }
        return true
    }

    /// shuffle 阶段 plan：仅重排常规参数，name/label 不变、无 synthetic。
    static func isShuffleOnlyPlan(_ plan: KoParamTransformPlan) -> Bool {
        guard case .augment = plan.mode else { return false }
        if plan.params.contains(where: \.isSynthetic) { return false }
        let origRegular = plan.originalParams.filter { !$0.isClosure }
        let curRegular = plan.params.filter { !$0.isClosure }
        guard origRegular.count == curRegular.count, origRegular.count >= 2 else { return false }
        guard Set(origRegular.map(\.name)) == Set(curRegular.map(\.name)) else { return false }
        for orig in origRegular {
            guard let cur = curRegular.first(where: { $0.name == orig.name }) else { return false }
            if cur.label != orig.label || cur.typeText != orig.typeText { return false }
        }
        return origRegular.map(\.name) != curRegular.map(\.name)
    }

    /// shuffle 且无需 rename 同步：按 name 重绑实参并按新声明顺序输出。
    static func shouldPreserveBindingsForShuffle(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        guard isShuffleOnlyPlan(plan) else { return false }
        if callUsesLegacyExternalLabel(call, plan: plan) || callNeedsRenameSync(call, plan: plan) {
            return false
        }
        return true
    }

    /// augment 且无需 rename 同步：保留原实参绑定，只补 synthetic。
    static func shouldPreserveBindingsForAugment(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        guard case .augment = plan.mode, plan.params.contains(where: \.isSynthetic) else { return false }
        if callUsesLegacyExternalLabel(call, plan: plan) || callNeedsRenameSync(call, plan: plan) {
            return false
        }
        return isAugmentOnlyPlan(plan)
    }

    static func rewriteCall(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        if plan.mode == .syncSignature {
            let regular = plan.params.filter { !$0.isTrailingClosureParam }
            let regularCount = regular.count
            let callRegularSlots = callRegularArgumentCount(call: node, params: plan.params)
            let hasAnyValue = !node.arguments.isEmpty || node.trailingClosure != nil

            if hasAnyValue, callRegularSlots < regularCount {
                if canAppendMissingArgsOnly(node, plan: plan) {
                    return appendMissingCallArgs(node, plan: plan)
                }
                return rebuildCallByArgumentOrder(node, plan: plan)
            }
            let requiredCount = regular.filter { spec in
                !KoParamArgumentMapping.isOptionalAtCallSite(
                    originalName: spec.name,
                    currentSpec: spec,
                    originalParams: plan.originalParams
                )
            }.count
            if callRegularSlots == 0, requiredCount > 0 {
                return rebuildCallByArgumentOrder(node, plan: plan)
            }
            if canAppendMissingArgsOnly(node, plan: plan) {
                return appendMissingCallArgs(node, plan: plan)
            }
            if shouldRebuildCallByPosition(node, plan: plan) {
                return rebuildCallByArgumentOrder(node, plan: plan)
            }
            return node
        }
        let bindingParams = plan.originalParams
        let bindings = KoParamCallMatcher.bindings(
            from: node,
            declarationParams: bindingParams,
            trailingClosure: node.trailingClosure
        )
        var explicitArgs: [LabeledExprSyntax] = []
        var trailingClosure: ClosureExprSyntax? = nil

        if case .wrap(let kind) = plan.mode {
            let regularCount = plan.params.filter { !$0.isClosure }.count
            let filledSlots = node.arguments.count + (node.trailingClosure != nil ? 1 : 0)
            if filledSlots != regularCount, let rebuilt = rebuildWrapCallSync(node, plan: plan) {
                return rebuilt
            }
            if let bundleParam = plan.params.first(where: { !$0.isClosure }),
               node.arguments.count == 1,
               let only = node.arguments.first,
               matchesCallLabel(only.label?.text ?? "_", param: bundleParam),
               callArgumentTypeMismatch(expr: ExprSyntax(only.expression), param: bundleParam),
               let rebuilt = rebuildWrapCallSync(node, plan: plan)
                ?? patchDictionaryBindingMismatches(node, plan: plan)
            {
                return rebuilt
            }
            if let wrapped = KoParamWrapPlanner.wrapCallExpression(
                bindings: bindings,
                sourceParams: plan.wrappedSourceParams,
                kind: kind
            ) {
                explicitArgs.append(
                    KoParamSyntaxFactory.makeCallArgument(for: plan.params[0], expression: wrapped)
                )
            }
            for spec in plan.params where spec.isClosure {
                guard let expr = bindings[spec.name] else { continue }
                if let closure = expr.as(ClosureExprSyntax.self) {
                    trailingClosure = closure
                } else {
                    explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                }
            }
            if explicitArgs.isEmpty && trailingClosure == nil {
                if let patched = patchDictionaryBindingMismatches(node, plan: plan) {
                    return patched
                }
                return rewriteCallWithFilledParams(node, plan: plan, bindings: bindings)
            }
        } else if case .augment = plan.mode {
            if shouldPreserveBindingsForShuffle(node, plan: plan) {
                return rebuildShuffleOnlyCall(node, plan: plan)
            }
            if shouldPreserveBindingsForAugment(node, plan: plan) {
                return rebuildAugmentOnlyCall(node, plan: plan)
            }
            if callUsesLegacyExternalLabel(node, plan: plan) || callNeedsRenameSync(node, plan: plan) {
                return rebuildLegacyLabelCall(node, plan: plan)
            }
            let nonSyntheticRegular = plan.params.filter { !$0.isClosure && !$0.isSynthetic }
            if !nonSyntheticRegular.isEmpty,
               nonSyntheticRegular.allSatisfy({ bindings[$0.name] != nil })
            {
                for spec in plan.params {
                    if spec.isClosure {
                        if let expr = bindings[spec.name], let closure = expr.as(ClosureExprSyntax.self) {
                            trailingClosure = closure
                        }
                        continue
                    }
                    if let expr = bindings[spec.name] {
                        explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                    } else if spec.isSynthetic, let expr = missingArgExpression(for: spec, plan: plan) {
                        explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                    }
                }
            } else {
            let unlabeledOnly = node.arguments.compactMap { arg -> ExprSyntax? in
                if let label = arg.label?.text, label != "_" { return nil }
                return ExprSyntax(arg.expression)
            }
            if !unlabeledOnly.isEmpty, callHasUnlabeledAgainstLabeledParams(node, plan: plan) {
                if callNeedsRenameSync(node, plan: plan) {
                    return rebuildLegacyLabelCall(node, plan: plan)
                }
                return rebuildCallWithMandatoryLabels(node, plan: plan, unlabeledExprs: unlabeledOnly)
            }
            for spec in plan.params {
                if spec.isClosure {
                    if let expr = bindings[spec.name], let closure = expr.as(ClosureExprSyntax.self) {
                        trailingClosure = closure
                    }
                    continue
                }
                let bound = bindings[spec.name]
                if let expr = bound {
                    explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                    continue
                }
                if spec.isSynthetic, let expr = missingArgExpression(for: spec, plan: plan) {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr)
                    )
                    continue
                }
            }
            }
        }

        if explicitArgs.isEmpty && trailingClosure == nil {
            return node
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
        result = result.with(\.trailingClosure, trailingClosure)
        if !node.additionalTrailingClosures.isEmpty {
            result = result.with(\.additionalTrailingClosures, node.additionalTrailingClosures)
        }
        return result
    }

    /// 参数包装后：把旧的多实参调用（`enable: x, type: y` / `amount: a, currency: b`）收成单个 bundle 实参。
    static func bundleSourceBindings(
        from node: FunctionCallExprSyntax,
        sourceParams: [KoParamSpec],
        plan: KoParamTransformPlan
    ) -> [String: ExprSyntax] {
        var result: [String: ExprSyntax] = [:]
        var usedArgIndices = Set<Int>()
        let enumeratedArgs = Array(node.arguments.enumerated())
        for spec in sourceParams {
            let match = enumeratedArgs.first(where: { index, argument in
                guard !usedArgIndices.contains(index) else { return false }
                guard let label = argument.label?.text, label != "_" else { return false }
                return matchesCallLabel(label, param: spec)
            })
                ?? enumeratedArgs.first(where: { index, argument in
                    guard !usedArgIndices.contains(index) else { return false }
                    guard argument.label == nil || argument.label?.text == "_" else { return false }
                    let expr = unwrapInOut(ExprSyntax(argument.expression))
                    guard let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text else {
                        return false
                    }
                    return id == spec.name
                })
                ?? enumeratedArgs.first(where: { index, argument in
                    guard !usedArgIndices.contains(index) else { return false }
                    guard spec.label == "_" || spec.isUnlabeled else { return false }
                    return argument.label == nil || argument.label?.text == "_"
                })
            guard let match else { continue }
            usedArgIndices.insert(match.offset)
            result[spec.name] = ExprSyntax(match.element.expression)
        }
        if result.count != sourceParams.count {
            let bindings = KoParamCallMatcher.bindings(
                from: node,
                declarationParams: plan.originalParams,
                trailingClosure: node.trailingClosure
            )
            for spec in sourceParams where result[spec.name] == nil {
                if let bound = bindings[spec.name] {
                    result[spec.name] = bound
                }
            }
        }
        return result
    }

    private static func rebuildWrapCallSync(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax? {
        guard case .wrap(let kind) = plan.mode else { return nil }
        let sourceParams = plan.wrappedSourceParams.filter { !$0.isClosure }
        guard sourceParams.count >= 2 else { return nil }

        var bindingsMap = bundleSourceBindings(from: node, sourceParams: sourceParams, plan: plan)
        if bindingsMap.count != sourceParams.count {
            if kind == .tuple,
               node.arguments.count == 1,
               let bundleParam = plan.params.first(where: { !$0.isClosure && isTupleBundleType($0.typeText) }),
               let only = node.arguments.first,
               matchesCallLabel(only.label?.text ?? "_", param: bundleParam),
               callArgumentTypeMismatch(expr: ExprSyntax(only.expression), param: bundleParam)
            {
                bindingsMap = Dictionary(
                    uniqueKeysWithValues: sourceParams.map { ($0.name, KoParamSyntaxFactory.parseExpr($0.name)) }
                )
            } else {
                let exprs = sourceParams.map { spec in
                    missingArgExpression(for: spec, plan: plan)
                        ?? KoParamSyntaxFactory.parseExpr(spec.name)
                }
                bindingsMap = Dictionary(uniqueKeysWithValues: zip(sourceParams, exprs).map { ($0.name, $1) })
            }
            guard bindingsMap.count == sourceParams.count else { return nil }
        }

        guard let wrapped = KoParamWrapPlanner.wrapCallExpression(
            bindings: bindingsMap,
            sourceParams: sourceParams,
            kind: kind
        ) else { return nil }
        guard let bundleParam = plan.params.first(where: { !$0.isClosure }) else { return nil }

        var explicitArgs: [LabeledExprSyntax] = [
            KoParamSyntaxFactory.makeCallArgument(for: bundleParam, expression: wrapped)
        ]
        var trailingClosure: ClosureExprSyntax? = node.trailingClosure
        for spec in plan.params where spec.isClosure {
            if let trailing = node.trailingClosure {
                trailingClosure = trailing
            } else if let expr = bindingsMap[spec.name], let closure = expr.as(ClosureExprSyntax.self) {
                explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: ExprSyntax(closure)))
            }
        }

        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        var result = node.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if result.leftParen == nil {
            result = result.with(\.leftParen, .leftParenToken())
            result = result.with(\.rightParen, .rightParenToken())
        }
        result = result.with(\.trailingClosure, trailingClosure)
        if !node.additionalTrailingClosures.isEmpty {
            result = result.with(\.additionalTrailingClosures, node.additionalTrailingClosures)
        }
        return result
    }

    private static func rewriteCallWithFilledParams(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        bindings: [String: ExprSyntax]
    ) -> FunctionCallExprSyntax {
        _ = bindings
        guard case .wrap = plan.mode else { return node }
        if let rebuilt = rebuildWrapCallSync(node, plan: plan) {
            return rebuilt
        }
        let filled = KoParamTransformPlan(
            methodName: plan.methodName,
            originalParams: plan.originalParams,
            params: plan.params,
            mode: .augment,
            isStatic: plan.isStatic,
            isPriorityBatch: plan.isPriorityBatch,
            unwrapStatements: plan.unwrapStatements,
            wrappedSourceParams: plan.wrappedSourceParams
        )
        return rewriteCall(node, plan: filled)
    }

    static func callHasLabelForSync(_ label: String, orName name: String, in call: FunctionCallExprSyntax) -> Bool {
        callHasLabel(label, orName: name, in: call)
    }

    /// 声明形参在调用点是否已有合法实参（结合 `bindings`，避免多个 `_` 形参共用一个无 label 位）。
    static func paramIsSatisfied(
        _ spec: KoParamSpec,
        in call: FunctionCallExprSyntax,
        bindings: [String: ExprSyntax]
    ) -> Bool {
        guard let binding = bindings[spec.name] else { return false }
        if callArgumentTypeMismatch(expr: binding, param: spec, call: call) { return false }
        if isSyntheticBoolLiteral(binding), spec.typeText.contains("Bool") {
            return false
        }
        if !spec.isUnlabeled, spec.label != "_", spec.label != spec.name {
            if !callHasLabel(spec.label, in: call) { return false }
        } else if callHasLabel(spec.label, orName: spec.name, in: call) {
            return true
        }
        return spec.label == "_" || spec.label == spec.name
    }

    private static func callHasLabel(_ label: String, in call: FunctionCallExprSyntax) -> Bool {
        call.arguments.contains { $0.label?.text == label }
    }

    /// 历史无 label 位序传参：拒绝明显类型冲突（`vc` → `String`），但不因变量名不在白名单而拒绝引用实参。
    static func acceptsPositionalCallExpression(
        _ expr: ExprSyntax,
        for param: KoParamSpec,
        tupleForwards: [String: ExprSyntax] = [:]
    ) -> Bool {
        let bindingExpr = KoTupleMemberForwardTable.bindingExpression(for: expr, forwards: tupleForwards)
        // 显式转型提供了比引用类型启发式更可靠的类型信息；不匹配时也不得继续宽松回退。
        if asCastTargetTypeText(bindingExpr) != nil {
            return expressionMatchesAsCast(bindingExpr, param: param)
        }
        if acceptsCallExpression(bindingExpr, for: param) { return true }
        if isStringLikeParamType(param.typeText) {
            return acceptsPositionalStringLikeExpression(bindingExpr, tupleForwards: tupleForwards)
        }
        if expectsDictionaryType(param) {
            return acceptsPositionalDictionaryExpression(expr)
        }
        if isNumericParamType(param.typeText) {
            return acceptsPositionalNumericExpression(expr)
        }
        if isStringArrayParamType(param.typeText) {
            return acceptsPositionalStringArrayExpression(expr)
        }
        if isArrayParamType(param.typeText) {
            return acceptsPositionalArrayExpression(expr)
        }
        if expectsDataType(param) {
            return acceptsPositionalDataExpression(expr, for: param)
        }
        if KoParamLiteralDefaults.isReferenceType(param.typeText),
           expressionReferencesParamName(expr, param: param)
        {
            return true
        }
        if expressionMatchesReferenceLikeArgument(expr, param: param) {
            return true
        }
        let unwrapped = unwrapForPositionalBinding(expr)
        guard unwrapped.as(DeclReferenceExprSyntax.self) != nil else { return false }
        let type = normalizedTypeToken(param.typeText)
        if type.contains("Bool") { return true }
        if !isPlainStringType(param.typeText) && !isNumericParamType(param.typeText) {
            return true
        }
        if type.contains("CGFloat") || type.contains("Double") || type.contains("Int") || type.contains("UInt") {
            return false
        }
        if KoParamLiteralDefaults.isReferenceType(param.typeText) {
            return !isInvalidPlaceholderExpression(expr)
        }
        return false
    }

    /// `String` / `String?` 位序实参：字面量、下标、拼接表达式、非 VC/View 变量名。
    private static func acceptsPositionalStringLikeExpression(
        _ expr: ExprSyntax,
        tupleForwards: [String: ExprSyntax] = [:]
    ) -> Bool {
        let expr = unwrapParenthesizedOrSingleTuple(expr)
        if expr.as(StringLiteralExprSyntax.self) != nil { return true }
        if exprLooksStringLike(expr) { return true }
        if isSubscriptLike(expr) { return true }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
            return !isObviousNonStringVariableName(id)
        }
        if expr.as(MemberAccessExprSyntax.self) != nil {
            // `message.name` 等属性访问；`bundle.surface` 走 tupleForwards 解析后再匹配类型。
            return !KoTupleMemberForwardTable.hasTupleForward(for: expr, forwards: tupleForwards)
        }
        if expr.as(FunctionCallExprSyntax.self) != nil { return true }
        if expr.as(InfixOperatorExprSyntax.self) != nil { return true }
        if expr.as(AsExprSyntax.self) != nil { return true }
        if expr.as(IfExprSyntax.self) != nil { return true }
        if expr.as(DeclReferenceExprSyntax.self) == nil,
           !isObviousNonStringCompositeExpression(expr)
        {
            return true
        }
        return false
    }

    private static func isObviousNonStringCompositeExpression(_ expr: ExprSyntax) -> Bool {
        if expr.as(BooleanLiteralExprSyntax.self) != nil { return true }
        if expr.as(IntegerLiteralExprSyntax.self) != nil { return true }
        if expr.as(FloatLiteralExprSyntax.self) != nil { return true }
        if expr.as(ArrayExprSyntax.self) != nil { return true }
        if expr.as(DictionaryExprSyntax.self) != nil { return true }
        if expr.as(ClosureExprSyntax.self) != nil { return true }
        return false
    }

    /// `expr as? T` / `as! T`：含 SwiftSyntax 未折叠的 `SequenceExpr`（`call as? Type`）。
    static func asCastTargetTypeText(_ expr: ExprSyntax) -> String? {
        if let asExpr = expr.as(AsExprSyntax.self) {
            return asExpr.type.trimmedDescription
        }
        guard let seq = expr.as(SequenceExprSyntax.self) else { return nil }
        let elements = Array(seq.elements)
        // 仅接受完整表达式就是一次转型；`x as? T != nil` 的结果类型是 Bool，不能按 T 绑定。
        guard elements.count == 3 else { return nil }
        let op = elements[1]
        guard op.is(AsExprSyntax.self) || op.is(UnresolvedAsExprSyntax.self) else { return nil }
        return elements[2].trimmedDescription
    }

    private static func expressionMatchesAsCast(_ expr: ExprSyntax, param: KoParamSpec) -> Bool {
        guard let castType = asCastTargetTypeText(expr) else { return false }
        let castNorm = normalizedTypeToken(castType)
        let paramNorm = normalizedTypeToken(param.typeText)
        guard !castNorm.isEmpty, !paramNorm.isEmpty else { return false }
        return castNorm == paramNorm
    }

    /// 剥除不影响语义的包装（`()` / `!` / `?` / `try` / `as` / `is` / `&`），供位序类型判断；绑定仍保留原始 AST。
    static func unwrapForPositionalBinding(_ expr: ExprSyntax) -> ExprSyntax {
        var current = expr
        while true {
            if let inoutExpr = current.as(InOutExprSyntax.self) {
                current = ExprSyntax(inoutExpr.expression)
                continue
            }
            if let tuple = current.as(TupleExprSyntax.self), tuple.elements.count == 1,
               let only = tuple.elements.first
            {
                current = ExprSyntax(only.expression)
                continue
            }
            if let force = current.as(ForceUnwrapExprSyntax.self) {
                current = ExprSyntax(force.expression)
                continue
            }
            if let optional = current.as(OptionalChainingExprSyntax.self) {
                current = ExprSyntax(optional.expression)
                continue
            }
            if let tryExpr = current.as(TryExprSyntax.self) {
                current = ExprSyntax(tryExpr.expression)
                continue
            }
            if let seq = current.as(SequenceExprSyntax.self) {
                let elements = Array(seq.elements)
                if elements.count >= 2 {
                    let op = elements[1]
                    if op.is(AsExprSyntax.self)
                        || op.is(UnresolvedAsExprSyntax.self)
                        || op.is(IsExprSyntax.self)
                    {
                        current = ExprSyntax(elements[0])
                        continue
                    }
                }
            }
            if let asExpr = current.as(AsExprSyntax.self) {
                current = ExprSyntax(asExpr.expression)
                continue
            }
            if let isExpr = current.as(IsExprSyntax.self) {
                current = ExprSyntax(isExpr.expression)
                continue
            }
            break
        }
        return current
    }

    /// 无 label 位序实参按变量名匹配时，从 `foo!` / `foo as! T` / `try foo` 等取根标识符。
    static func positionalBindingRootName(_ expr: ExprSyntax) -> String? {
        unwrapForPositionalBinding(expr).as(DeclReferenceExprSyntax.self)?.baseName.text
    }

    /// `targets[0] as! UIView` 等同数组下标转发：同一调用内按整数下标收集，避免与 `root`/`container` 按名绑定混用。
    static func targetsSubscriptBindings(from call: FunctionCallExprSyntax) -> (arrayName: String, bindings: [Int: ExprSyntax])? {
        var map: [Int: ExprSyntax] = [:]
        var arrayName: String?
        for argument in call.arguments {
            var raw = ExprSyntax(argument.expression)
            if let inoutExpr = raw.as(InOutExprSyntax.self) {
                raw = ExprSyntax(inoutExpr.expression)
            }
            let core = unwrapForPositionalBinding(raw)
            guard let sub = core.as(SubscriptCallExprSyntax.self),
                  let base = sub.calledExpression.as(DeclReferenceExprSyntax.self)?.baseName.text,
                  let indexExpr = sub.arguments.first?.expression.as(IntegerLiteralExprSyntax.self),
                  let index = Int(indexExpr.literal.text)
            else { continue }
            if let arrayName, arrayName != base { return nil }
            arrayName = base
            map[index] = raw
        }
        guard let arrayName, !arrayName.isEmpty, !map.isEmpty else { return nil }
        return (arrayName, map)
    }

    /// 仅当「全部无 label 实参均为同一数组下标」或调用前存在 `let name: [Any] = […]` 且元素个数与形参一致时，才按 `name[i]` 占满各形参位。
    static func targetsSubscriptForwardingContext(
        from call: FunctionCallExprSyntax,
        originalParams: [KoParamSpec]
    ) -> (arrayName: String, bindings: [Int: ExprSyntax])? {
        guard let (arrayName, subs) = targetsSubscriptBindings(from: call) else { return nil }
        let regular = originalParams.filter { !$0.isClosure }
        if callUsesOnlyTargetsSubscriptArguments(from: call, arrayName: arrayName) {
            guard subs.keys.sorted() == Array(0 ..< subs.count) else { return nil }
            return (arrayName, subs)
        }
        if let literalCount = anyArrayLiteralElementCountBeforeCall(from: call, arrayName: arrayName) {
            guard literalCount == regular.count else { return nil }
            return (arrayName, subs)
        }
        return nil
    }

    /// `let targets: [Any] = [root, container, vc]` → 参数名到下标。
    static func targetsArrayLiteralNameToIndex(
        from call: FunctionCallExprSyntax,
        arrayName: String
    ) -> [String: Int]? {
        guard let array = arrayLiteralBeforeCall(from: call, arrayName: arrayName) else { return nil }
        var map: [String: Int] = [:]
        for (index, element) in array.elements.enumerated() {
            guard let name = positionalBindingRootName(ExprSyntax(element.expression)) else { continue }
            map[name] = index
        }
        return map.isEmpty ? nil : map
    }

    private static func arrayLiteralBeforeCall(
        from call: FunctionCallExprSyntax,
        arrayName: String
    ) -> ArrayExprSyntax? {
        var current: Syntax? = Syntax(call)
        while let parent = current?.parent {
            if let block = parent.as(CodeBlockSyntax.self),
               let array = arrayLiteralExpr(in: block, before: call, arrayName: arrayName)
            {
                return array
            }
            current = parent
        }
        return nil
    }

    private static func arrayLiteralExpr(
        in block: CodeBlockSyntax,
        before node: FunctionCallExprSyntax,
        arrayName: String
    ) -> ArrayExprSyntax? {
        for stmt in block.statements {
            if statementContains(stmt, node: Syntax(node)) { break }
            if let array = arrayLiteralExpr(in: stmt, arrayName: arrayName) {
                return array
            }
        }
        return nil
    }

    private static func arrayLiteralExpr(
        in stmt: CodeBlockItemSyntax,
        arrayName: String
    ) -> ArrayExprSyntax? {
        guard let varDecl = stmt.item.as(VariableDeclSyntax.self) else { return nil }
        for binding in varDecl.bindings {
            guard let pattern = binding.pattern.as(IdentifierPatternSyntax.self),
                  pattern.identifier.text == arrayName
            else { continue }
            guard let typeText = binding.typeAnnotation?.type.description,
                  typeText.contains("[Any]")
            else { continue }
            return binding.initializer?.value.as(ArrayExprSyntax.self)
        }
        return nil
    }

    private static func callUsesOnlyTargetsSubscriptArguments(
        from call: FunctionCallExprSyntax,
        arrayName: String
    ) -> Bool {
        var sawUnlabeled = false
        for argument in call.arguments {
            guard argument.label == nil || argument.label?.text == "_" else { continue }
            sawUnlabeled = true
            var raw = ExprSyntax(argument.expression)
            if let inoutExpr = raw.as(InOutExprSyntax.self) {
                raw = ExprSyntax(inoutExpr.expression)
            }
            let core = unwrapForPositionalBinding(raw)
            guard let sub = core.as(SubscriptCallExprSyntax.self),
                  let base = sub.calledExpression.as(DeclReferenceExprSyntax.self)?.baseName.text,
                  base == arrayName
            else { return false }
        }
        return sawUnlabeled
    }

    private static func anyArrayLiteralElementCountBeforeCall(
        from call: FunctionCallExprSyntax,
        arrayName: String
    ) -> Int? {
        var current: Syntax? = Syntax(call)
        while let parent = current?.parent {
            if let block = parent.as(CodeBlockSyntax.self),
               let count = anyArrayLiteralElementCount(in: block, before: call, arrayName: arrayName)
            {
                return count
            }
            current = parent
        }
        return nil
    }

    private static func anyArrayLiteralElementCount(
        in block: CodeBlockSyntax,
        before node: FunctionCallExprSyntax,
        arrayName: String
    ) -> Int? {
        for stmt in block.statements {
            if statementContains(stmt, node: Syntax(node)) { break }
            if let count = anyArrayLiteralElementCount(in: stmt, arrayName: arrayName) {
                return count
            }
        }
        return nil
    }

    private static func anyArrayLiteralElementCount(
        in stmt: CodeBlockItemSyntax,
        arrayName: String
    ) -> Int? {
        guard let varDecl = stmt.item.as(VariableDeclSyntax.self) else { return nil }
        for binding in varDecl.bindings {
            guard let pattern = binding.pattern.as(IdentifierPatternSyntax.self),
                  pattern.identifier.text == arrayName
            else { continue }
            guard let typeText = binding.typeAnnotation?.type.description,
                  typeText.contains("[Any]")
            else { continue }
            guard let array = binding.initializer?.value.as(ArrayExprSyntax.self) else { continue }
            return array.elements.count
        }
        return nil
    }

    static func targetsSubscriptExpression(
        forOriginalName name: String,
        targetSpec: KoParamSpec,
        originalParams: [KoParamSpec],
        from call: FunctionCallExprSyntax
    ) -> ExprSyntax? {
        guard let (arrayName, subs) = targetsSubscriptForwardingContext(
            from: call,
            originalParams: originalParams
        ) else { return nil }
        let regular = originalParams.filter { !$0.isClosure }
        let index: Int?
        if let nameMap = targetsArrayLiteralNameToIndex(from: call, arrayName: arrayName) {
            index = nameMap[name]
        } else {
            index = regular.firstIndex(where: { $0.name == name })
        }
        guard let index else { return nil }
        if let expr = subs[index] {
            return expr
        }
        if regular.count == 1, subs.count == 1, let only = subs.values.first {
            return only
        }
        return synthesizedTargetsSubscriptCast(arrayName: arrayName, index: index, param: targetSpec)
    }

    static func synthesizedTargetsSubscriptCast(
        arrayName: String,
        index: Int,
        param: KoParamSpec
    ) -> ExprSyntax? {
        let cast: String
        if param.typeText.contains("UIViewController") {
            cast = "UIViewController"
        } else if param.typeText.contains("UIView") {
            cast = "UIView"
        } else {
            cast = param.typeText.trimmingCharacters(in: .whitespaces)
        }
        return KoParamSyntaxFactory.parseExpr("\(arrayName)[\(index)] as! \(cast)")
    }

    /// `(expr)` / 单元素 tuple / 强制解包等：位序绑定按解包后表达式判断类型。
    private static func unwrapParenthesizedOrSingleTuple(_ expr: ExprSyntax) -> ExprSyntax {
        unwrapForPositionalBinding(expr)
    }

    /// `[String: Any]` / `[String: String]` 位序实参：字典字面量、下标、非 VC/标量变量名。
    private static func acceptsPositionalDictionaryExpression(_ expr: ExprSyntax) -> Bool {
        let expr = unwrapParenthesizedOrSingleTuple(expr)
        if expressionLooksDictionaryLike(expr) { return true }
        if isSubscriptLike(expr) { return true }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
            return !isObviousNonDictionaryVariableName(id)
        }
        if expr.as(DeclReferenceExprSyntax.self) == nil,
           !isObviousNonStringCompositeExpression(expr)
        {
            return true
        }
        return false
    }

    /// `Data` 位序传参：变量名可与形参 internal name 不同（如 `ko_receiptEncode(raw)` → `_ data`）。
    private static func acceptsPositionalDataExpression(_ expr: ExprSyntax, for param: KoParamSpec) -> Bool {
        let expr = unwrapParenthesizedOrSingleTuple(expr)
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
            if matchesDataArgumentName(id, param: param) { return true }
            return !isObviousNonDataVariableName(id)
        }
        return expr.as(FunctionCallExprSyntax.self) != nil
    }

    private static func isObviousNonDataVariableName(_ id: String) -> Bool {
        isObviousNonDictionaryVariableName(id)
    }

    private static func isObviousNonDictionaryVariableName(_ id: String) -> Bool {
        [
            "vc", "viewController", "web", "webView", "host", "progress", "view", "self",
            "gestureRecognizer", "attribution", "response", "request", "navigation", "queue",
            "transaction", "presenter", "root", "controller", "top", "uuid", "orderNo",
            "goodsCode", "name", "title", "path", "script", "order", "t", "cb",
        ].contains(id)
    }

    private static func isNumericParamType(_ typeText: String) -> Bool {
        let type = normalizedTypeToken(typeText)
        return type.contains("CGFloat") || type.contains("Double") || type.contains("Int") || type.contains("UInt")
    }

    /// 数值位序实参：字面量、`max(...)`/成员运算等非引用表达式。
    private static func acceptsPositionalNumericExpression(_ expr: ExprSyntax) -> Bool {
        let expr = unwrapParenthesizedOrSingleTuple(expr)
        if expr.as(IntegerLiteralExprSyntax.self) != nil { return true }
        if expr.as(FloatLiteralExprSyntax.self) != nil { return true }
        if expr.as(DeclReferenceExprSyntax.self) == nil { return true }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
            return !isObviousNonNumericVariableName(id)
        }
        return false
    }

    private static func isObviousNonNumericVariableName(_ id: String) -> Bool {
        [
            "vc", "viewController", "web", "webView", "host", "progress", "view", "self",
            "gestureRecognizer", "attribution", "response", "request", "navigation", "queue",
            "transaction", "presenter", "root", "controller", "top", "webView",
        ].contains(id)
    }

    private static func isStringArrayParamType(_ typeText: String) -> Bool {
        normalizedTypeToken(typeText).contains("[String]")
    }

    private static func isArrayParamType(_ typeText: String) -> Bool {
        let type = normalizedTypeToken(typeText)
        return type.contains("[") && type.hasSuffix("]")
    }

    /// `[String]` 位序实参：`.components(...)` 等集合表达式、非常见标量变量名。
    private static func acceptsPositionalStringArrayExpression(_ expr: ExprSyntax) -> Bool {
        let expr = unwrapParenthesizedOrSingleTuple(expr)
        if expr.as(FunctionCallExprSyntax.self) != nil { return true }
        if expr.as(MemberAccessExprSyntax.self) != nil { return true }
        if isSubscriptLike(expr) { return true }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
            return !isObviousNonStringArrayVariableName(id)
        }
        if expr.as(DeclReferenceExprSyntax.self) == nil,
           !isObviousNonStringCompositeExpression(expr)
        {
            return true
        }
        return false
    }

    private static func isObviousNonStringArrayVariableName(_ id: String) -> Bool {
        [
            "vc", "viewController", "web", "webView", "host", "progress", "view", "self",
            "gestureRecognizer", "attribution", "response", "request", "navigation", "queue",
            "transaction", "presenter", "root", "controller", "top", "body", "map", "cb",
        ].contains(id)
    }

    /// `[Notification.Name]` 等数组位序实参：工厂调用、成员链、数组字面量、数组变量名。
    private static func acceptsPositionalArrayExpression(_ expr: ExprSyntax) -> Bool {
        let expr = unwrapParenthesizedOrSingleTuple(expr)
        if expr.as(ArrayExprSyntax.self) != nil { return true }
        if expr.as(FunctionCallExprSyntax.self) != nil { return true }
        if expr.as(MemberAccessExprSyntax.self) != nil { return true }
        if isSubscriptLike(expr) { return true }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
            return !isObviousNonArrayVariableName(id)
        }
        if expr.as(DeclReferenceExprSyntax.self) == nil,
           !isObviousNonStringCompositeExpression(expr)
        {
            return true
        }
        return false
    }

    private static func isObviousNonArrayVariableName(_ id: String) -> Bool {
        [
            "vc", "viewController", "web", "webView", "host", "progress", "view", "self",
            "gestureRecognizer", "attribution", "response", "request", "navigation", "queue",
            "transaction", "presenter", "root", "controller", "top", "body", "cb", "path",
            "data", "parameters", "json", "error",
        ].contains(id)
    }

    private static func isStringLikeParamType(_ typeText: String) -> Bool {
        isPlainStringType(typeText)
    }

    private static func isObviousNonStringVariableName(_ id: String) -> Bool {
        [
            "vc", "viewController", "web", "webView", "host", "progress", "view", "self",
            "gestureRecognizer", "attribution", "response", "request", "navigation", "queue",
            "transaction", "presenter", "root", "controller", "top",
        ].contains(id)
    }

    static func callNeedsRenameSync(_ call: FunctionCallExprSyntax, plan: KoParamTransformPlan) -> Bool {
        let labelRemap = deriveLabelRemap(
            originalParams: plan.originalParams,
            currentParams: plan.params
        )
        guard !labelRemap.isEmpty else { return false }
        for spec in plan.params where !spec.isClosure && !spec.isUnlabeled && spec.label != "_" {
            if !callHasLabel(spec.label, in: call) { return true }
        }
        return false
    }

    static func patchDictionaryBindingMismatches(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax? {
        var call = call
        var changed = false
        if let bundlePatched = patchBundleWrapCallMismatches(call, plan: plan) {
            call = bundlePatched
            changed = true
        }
        if let dictWrapPatched = patchDictionaryWrapCallMismatches(call, plan: plan) {
            call = dictWrapPatched
            changed = true
        }
        if let boolPatched = patchLabeledBindingMismatches(call, plan: plan) {
            call = boolPatched
            changed = true
        }
        if let dictPatched = patchDictionaryBindingMismatchesOnly(call, plan: plan) {
            call = dictPatched
            changed = true
        }
        if let unlabeledPatched = patchUnlabeledDictionaryLiteralMisbinds(call, plan: plan) {
            call = unlabeledPatched
            changed = true
        }
        return changed ? call : nil
    }

    /// `enable: x, type: y` → `enable: (x, y)` 当声明已 bundle 包装为 tuple。
    private static func patchBundleWrapCallMismatches(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax? {
        let origRegular = plan.originalParams.filter { !$0.isClosure }
        guard origRegular.count >= 2 else { return nil }
        guard let bundle = plan.params.first(where: { !$0.isClosure && isTupleBundleType($0.typeText) }) else {
            return nil
        }
        if let existingBindings = tupleBindingsFromBundledCall(
            call,
            bundle: bundle,
            sourceParams: origRegular
        ) {
            let (repaired, changed) = repairWrapSourceBindings(
                existingBindings,
                sourceParams: origRegular,
                plan: plan,
                call: call
            )
            guard changed else { return nil }
            return rebuildTupleWrapCall(
                call,
                plan: plan,
                bundle: bundle,
                bindings: repaired,
                sourceParams: origRegular
            )
        }
        let bindings: [String: ExprSyntax]
        if call.arguments.count == 1,
           let only = call.arguments.first,
           matchesCallLabel(only.label?.text ?? "_", param: bundle),
           callArgumentTypeMismatch(expr: ExprSyntax(only.expression), param: bundle)
        {
            var mapped = Dictionary(uniqueKeysWithValues: origRegular.map {
                ($0.name, KoParamSyntaxFactory.parseExpr($0.name))
            })
            mapped = repairWrapSourceBindings(
                mapped,
                sourceParams: origRegular,
                plan: plan,
                call: call
            ).bindings
            bindings = mapped
        } else {
            var mapped = renameBindingsPreservingCallOrder(from: call, sourceParams: origRegular)
            for spec in origRegular where mapped[spec.name] == nil {
                mapped[spec.name] = missingArgExpression(for: spec, plan: plan)
                    ?? KoParamSyntaxFactory.parseExpr(spec.name)
            }
            bindings = repairWrapSourceBindings(
                mapped,
                sourceParams: origRegular,
                plan: plan,
                call: call
            ).bindings
        }
        guard origRegular.allSatisfy({ bindings[$0.name] != nil }) else { return nil }
        return rebuildTupleWrapCall(
            call,
            plan: plan,
            bundle: bundle,
            bindings: bindings,
            sourceParams: origRegular
        )
    }

    private static func rebuildTupleWrapCall(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        bundle: KoParamSpec,
        bindings: [String: ExprSyntax],
        sourceParams: [KoParamSpec]
    ) -> FunctionCallExprSyntax? {
        guard let wrapped = KoParamWrapPlanner.wrapCallExpression(
            bindings: bindings,
            sourceParams: sourceParams,
            kind: .tuple
        ) else { return nil }
        var explicitArgs: [LabeledExprSyntax] = [
            KoParamSyntaxFactory.makeCallArgument(for: bundle, expression: wrapped)
        ]
        for spec in plan.params where spec.isClosure {
            if let trailing = call.trailingClosure {
                explicitArgs.append(
                    KoParamSyntaxFactory.makeCallArgument(for: spec, expression: ExprSyntax(trailing))
                )
            }
        }
        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        var result = call.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if result.leftParen == nil, !explicitArgs.isEmpty {
            result = result.with(\.leftParen, .leftParenToken()).with(\.rightParen, .rightParenToken())
        }
        return result.with(\.trailingClosure, nil)
    }

    private static func tupleBindingsFromBundledCall(
        _ call: FunctionCallExprSyntax,
        bundle: KoParamSpec,
        sourceParams: [KoParamSpec]
    ) -> [String: ExprSyntax]? {
        guard call.arguments.count == 1,
              let only = call.arguments.first,
              matchesCallLabel(only.label?.text ?? "_", param: bundle),
              let tuple = only.expression.as(TupleExprSyntax.self),
              tuple.elements.count == sourceParams.count
        else { return nil }
        var bindings: [String: ExprSyntax] = [:]
        for (spec, element) in zip(sourceParams, tuple.elements) {
            bindings[spec.name] = ExprSyntax(element.expression)
        }
        return bindings
    }

    /// 包装源参数绑定：`returnData` 等形参名误当局部变量时改为字面量/默认值。
    private static func wrapSourceBindingExpression(
        for spec: KoParamSpec,
        plan: KoParamTransformPlan,
        preferred: ExprSyntax?,
        call: FunctionCallExprSyntax? = nil
    ) -> ExprSyntax {
        if let preferred {
            if let id = preferred.as(DeclReferenceExprSyntax.self)?.baseName.text,
               id == spec.name,
               let fill = missingArgExpression(for: spec, plan: plan)
            {
                if let call,
                   recoverLocalDeclReference(from: call, names: [id]) != nil
                {
                    return preferred
                }
                return fill
            }
            return preferred
        }
        if let fill = missingArgExpression(for: spec, plan: plan) {
            return fill
        }
        return KoParamSyntaxFactory.parseExpr(spec.name)
    }

    private static func repairWrapSourceBindings(
        _ bindings: [String: ExprSyntax],
        sourceParams: [KoParamSpec],
        plan: KoParamTransformPlan,
        call: FunctionCallExprSyntax
    ) -> (bindings: [String: ExprSyntax], changed: Bool) {
        var result = bindings
        var changed = false
        for spec in sourceParams {
            guard let existing = result[spec.name] else { continue }
            let repaired = wrapSourceBindingExpression(
                for: spec,
                plan: plan,
                preferred: existing,
                call: call
            )
            if repaired.trimmedDescription != existing.trimmedDescription {
                result[spec.name] = repaired
                changed = true
            }
        }
        return (result, changed)
    }

    /// `["key": key, "returnData": returnData]` → `returnData: false` 等 dictionary wrap 误绑。
    private static func patchDictionaryWrapCallMismatches(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax? {
        guard case .wrap(.dictionary) = plan.mode else { return nil }
        let origRegular = plan.originalParams.filter { !$0.isClosure }
        guard origRegular.count >= 2 else { return nil }
        guard let bundle = plan.params.first(where: {
            !$0.isClosure && KoParamLiteralDefaults.isDictionaryType($0.typeText)
        }) else {
            return nil
        }

        var bindings = renameBindingsPreservingCallOrder(from: call, sourceParams: origRegular)
        if let only = call.arguments.first,
           matchesCallLabel(only.label?.text ?? "_", param: bundle),
           let dict = only.expression.as(DictionaryExprSyntax.self)
        {
            for spec in origRegular {
                let dictKey = spec.isUnlabeled || spec.label == "_" ? spec.name : spec.label
                if let value = dictionaryLiteralValue(forKey: dictKey, in: dict) {
                    bindings[spec.name] = value
                }
            }
        }

        var changed = false
        for spec in origRegular {
            if let existing = bindings[spec.name],
               spec.typeText.contains("Bool"),
               let id = existing.as(DeclReferenceExprSyntax.self)?.baseName.text,
               id == spec.name,
               let fill = missingArgExpression(for: spec, plan: plan)
            {
                bindings[spec.name] = fill
                changed = true
            } else if bindings[spec.name] == nil,
                      let fill = missingArgExpression(for: spec, plan: plan)
            {
                bindings[spec.name] = fill
                changed = true
            }
        }
        guard changed else { return nil }
        guard origRegular.allSatisfy({ bindings[$0.name] != nil }) else { return nil }
        guard let wrapped = KoParamWrapPlanner.wrapCallExpression(
            bindings: bindings,
            sourceParams: origRegular,
            kind: .dictionary
        ) else { return nil }

        var explicitArgs: [LabeledExprSyntax] = [
            KoParamSyntaxFactory.makeCallArgument(for: bundle, expression: wrapped)
        ]
        for spec in plan.params where spec.isClosure {
            if let trailing = call.trailingClosure {
                explicitArgs.append(
                    KoParamSyntaxFactory.makeCallArgument(for: spec, expression: ExprSyntax(trailing))
                )
            }
        }
        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        var result = call.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if result.leftParen == nil, !explicitArgs.isEmpty {
            result = result.with(\.leftParen, .leftParenToken()).with(\.rightParen, .rightParenToken())
        }
        return result.with(\.trailingClosure, nil)
    }

    private static func dictionaryLiteralValue(forKey key: String, in dict: DictionaryExprSyntax) -> ExprSyntax? {
        guard case .elements(let elements) = dict.content else { return nil }
        for element in elements {
            guard let keyText = stringLiteralText(from: ExprSyntax(element.key)), keyText == key else {
                continue
            }
            return ExprSyntax(element.value)
        }
        return nil
    }

    private static func stringLiteralText(from expr: ExprSyntax) -> String? {
        guard let literal = expr.as(StringLiteralExprSyntax.self) else { return nil }
        return literal.segments.compactMap { segment -> String? in
            guard case .stringSegment(let piece) = segment else { return nil }
            return piece.content.text
        }.joined()
    }

    private static func isTupleBundleType(_ typeText: String) -> Bool {
        let trimmed = typeText.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.hasPrefix("(") && trimmed.hasSuffix(")") && trimmed.contains(",")
    }

    private static func tupleElementCount(in typeText: String) -> Int {
        let trimmed = typeText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard trimmed.hasPrefix("("), trimmed.hasSuffix(")") else { return 0 }
        let inner = trimmed.dropFirst().dropLast()
        return inner.split(separator: ",").count
    }

    private static func patchDictionaryBindingMismatchesOnly(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax? {
        var args = Array(call.arguments)
        var changed = false
        for index in args.indices {
            let arg = args[index]
            guard let label = arg.label?.text, label != "_" else { continue }
            guard let param = plan.params.first(where: { matchesCallLabel(label, param: $0) }) else {
                continue
            }
            guard expectsDictionaryType(param) else { continue }
            let expr = ExprSyntax(arg.expression)
            if expressionSuppliesDictionaryValue(expr, containing: Syntax(call)) { continue }
            guard callArgumentTypeMismatch(expr: expr, param: param) else { continue }
            if hasEnclosingParameterLabelCollision(
                call: call,
                argumentLabel: label,
                argumentExpr: expr
            ) {
                if let fill = recoveryExpressionForMisboundBinding(
                    param: param,
                    plan: plan,
                    call: call,
                    expr: expr
                ) ?? missingArgExpression(for: param, plan: plan) {
                    args[index] = KoParamSyntaxFactory.makeCallArgument(for: param, expression: fill)
                    changed = true
                }
                continue
            }
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
                // `page: working` / `server: headers` 等 rename 后的字典局部变量；勿用 `[:]` 覆盖。
                let boundToNonDictionaryParam = plan.params.contains {
                    !$0.isClosure && $0.name == id && !expectsDictionaryType($0)
                }
                if !boundToNonDictionaryParam, id != param.name {
                    continue
                }
            }
            guard let fill = missingArgExpression(for: param, plan: plan) else { continue }
            args[index] = KoParamSyntaxFactory.makeCallArgument(for: param, expression: fill)
            changed = true
        }
        guard changed else { return nil }
        if args.count > 1 {
            for index in 0..<(args.count - 1) {
                args[index] = args[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        return call.with(\.arguments, LabeledExprListSyntax(args))
    }

    /// 无 label 的 `[:]` 被 positional 绑到 Bool 形参（如 `ko_loginHandleResponse(data, [:])` → `data isAuto:`）。
    private static func patchUnlabeledDictionaryLiteralMisbinds(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax? {
        let bindings = KoParamCallMatcher.bindings(
            from: call,
            declarationParams: plan.params,
            trailingClosure: call.trailingClosure
        )
        var args = Array(call.arguments)
        var changed = false
        for param in plan.params where !param.isClosure && !expectsDictionaryType(param) {
            guard param.typeText.contains("Bool") else { continue }
            guard let bound = bindings[param.name],
                  callArgumentTypeMismatch(expr: bound, param: param, call: call),
                  bound.as(DictionaryExprSyntax.self) != nil
            else { continue }
            guard let index = args.firstIndex(where: {
                ExprSyntax($0.expression).trimmedDescription == bound.trimmedDescription
            }) else { continue }
            guard let fill = recoveryExpressionForMisboundBinding(
                param: param,
                plan: plan,
                call: call,
                expr: bound
            ) ?? missingArgExpression(for: param, plan: plan) else { continue }
            args[index] = KoParamSyntaxFactory.makeCallArgument(for: param, expression: fill)
            changed = true
        }
        guard changed else { return nil }
        if args.count > 1 {
            for index in 0..<(args.count - 1) {
                args[index] = args[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        return call.with(\.arguments, LabeledExprListSyntax(args))
    }

    /// label 实参与声明类型不符时：优先用作用域内已有绑定恢复，否则补默认值。
    private static func patchLabeledBindingMismatches(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax? {
        var args = Array(call.arguments)
        var changed = false
        for index in args.indices {
            let arg = args[index]
            guard let label = arg.label?.text, label != "_" else { continue }
            guard let param = plan.params.first(where: { matchesCallLabel(label, param: $0) }) else {
                continue
            }
            guard !param.isClosure, !isTupleBundleType(param.typeText), !expectsDictionaryType(param) else { continue }
            let expr = ExprSyntax(arg.expression)
            let shouldPatch = shouldPatchLabeledBindingMismatch(
                expr: expr,
                param: param,
                plan: plan,
                call: call
            )
                || (hasEnclosingParameterLabelCollision(
                    call: call,
                    argumentLabel: label,
                    argumentExpr: expr
                ) && callArgumentTypeMismatch(expr: expr, param: param))
            guard shouldPatch else { continue }
            guard let fill = recoveryExpressionForMisboundBinding(
                param: param,
                plan: plan,
                call: call,
                expr: expr
            ) else { continue }
            args[index] = KoParamSyntaxFactory.makeCallArgument(for: param, expression: fill)
            changed = true
        }
        guard changed else { return nil }
        if args.count > 1 {
            for index in 0..<(args.count - 1) {
                args[index] = args[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        return call.with(\.arguments, LabeledExprListSyntax(args))
    }

    static func shouldPatchLabeledBindingMismatch(
        expr: ExprSyntax,
        param: KoParamSpec,
        plan: KoParamTransformPlan,
        call: FunctionCallExprSyntax? = nil
    ) -> Bool {
        guard callArgumentTypeMismatch(expr: expr, param: param, call: call) else { return false }
        if param.isSynthetic { return true }
        if let call,
           param.typeText.contains("Bool"),
           callHasAuthoritativeLabeledBinding(bound: expr, for: param, in: call),
           expr.as(DeclReferenceExprSyntax.self) != nil,
           !isLikelyNonBoolVariableReference(expr, in: call)
        {
            return false
        }
        if param.typeText.contains("Bool"),
           !param.isUnlabeled,
           param.label != "_",
           param.label != param.name,
           let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
           id == param.name
        {
            return true
        }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
           conflictingParamBinding(id: id, for: param, in: plan)
        {
            return true
        }
        if expr.as(IntegerLiteralExprSyntax.self) != nil || expr.as(FloatLiteralExprSyntax.self) != nil {
            return !isNumericTypeText(param.typeText)
        }
        if expr.as(DictionaryExprSyntax.self) != nil, !expectsDictionaryType(param) {
            return true
        }
        if expr.as(DeclReferenceExprSyntax.self) != nil, param.typeText.contains("Bool") {
            return true
        }
        return false
    }

    private static func conflictingParamBinding(
        id: String,
        for param: KoParamSpec,
        in plan: KoParamTransformPlan
    ) -> Bool {
        let pool = plan.params + plan.originalParams + plan.wrappedSourceParams
        return pool.contains {
            !$0.isClosure && $0.name == id && $0.name != param.name && $0.typeText != param.typeText
        }
    }

    private static func isNumericTypeText(_ typeText: String) -> Bool {
        let target = normalizedTypeToken(typeText)
        return target == "Int" || target == "UInt" || target == "Bool" || target == "CGFloat" || target == "Double"
    }

    private static func recoveryExpressionForMisboundBinding(
        param: KoParamSpec,
        plan: KoParamTransformPlan,
        call: FunctionCallExprSyntax,
        expr: ExprSyntax
    ) -> ExprSyntax? {
        var usedBindings = Set<String>()
        let labelRemap = deriveLabelRemap(originalParams: plan.originalParams, currentParams: plan.params)
        if let recovered = recoverArgumentExpression(
            for: param,
            from: call,
            plan: plan,
            labelRemap: labelRemap,
            usedBindings: &usedBindings
        ), !callArgumentTypeMismatch(expr: recovered, param: param) {
            return recovered
        }
        if let typed = recoverTypedOptionalBinding(from: call, matching: param) {
            return typed
        }
        for name in bindingLookupNames(for: param, plan: plan) {
            if let local = recoverLocalDeclReference(from: call, names: [name]),
               acceptsRecoveredReference(local, for: param)
            {
                return local
            }
        }
        for orig in plan.originalParams where orig.typeText == param.typeText {
            if let local = recoverLocalDeclReference(from: call, names: [orig.name]),
               acceptsRecoveredReference(local, for: param)
            {
                return local
            }
        }
        if expr.as(IntegerLiteralExprSyntax.self) != nil,
           KoParamLiteralDefaults.isReferenceType(param.typeText),
           let scoped = recoverUnusedLetBinding(in: call)
        {
            return scoped
        }
        return missingArgExpression(for: param, plan: plan)
    }

    /// `mapMappedCall` 输出实参类型不符时（如 `returnData: key` → Bool），恢复为默认值或作用域绑定。
    static func repairMisboundArgumentExpression(
        expr: ExprSyntax,
        param: KoParamSpec,
        call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> ExprSyntax? {
        guard callArgumentTypeMismatch(expr: expr, param: param) else { return nil }
        if param.typeText.contains("Bool"),
           callHasAuthoritativeLabeledBinding(bound: expr, for: param, in: call),
           expr.as(DeclReferenceExprSyntax.self) != nil,
           !isLikelyNonBoolVariableReference(expr, in: call)
        {
            return nil
        }
        guard shouldPatchLabeledBindingMismatch(expr: expr, param: param, plan: plan, call: call) else { return nil }
        return recoveryExpressionForMisboundBinding(
            param: param,
            plan: plan,
            call: call,
            expr: expr
        )
    }

    /// 作用域恢复的局部变量名不必与形参 internal name 相同（如 `progress` → `view`）。
    private static func acceptsRecoveredReference(_ expr: ExprSyntax, for param: KoParamSpec) -> Bool {
        guard expr.as(DeclReferenceExprSyntax.self) != nil else { return false }
        if KoParamLiteralDefaults.isReferenceType(param.typeText) {
            return true
        }
        return !callArgumentTypeMismatch(expr: expr, param: param)
    }

    private static func usedVariableNames(in call: FunctionCallExprSyntax) -> Set<String> {
        var names = Set<String>()
        for arg in call.arguments {
            if let id = variableName(from: ExprSyntax(arg.expression)) {
                names.insert(id)
            }
        }
        return names
    }

    private static func variableName(from expression: ExprSyntax) -> String? {
        if let inoutExpr = expression.as(InOutExprSyntax.self) {
            return inoutExpr.expression.as(DeclReferenceExprSyntax.self)?.baseName.text
        }
        return expression.as(DeclReferenceExprSyntax.self)?.baseName.text
    }

    /// 字面量误填引用形参时：取调用前最近且未在同调用中使用的 `let`/`guard let` 绑定。
    private static func recoverUnusedLetBinding(in call: FunctionCallExprSyntax) -> ExprSyntax? {
        let used = usedVariableNames(in: call)
        for name in letBoundNamesBeforeCall(in: call).reversed() where !used.contains(name) {
            return KoParamSyntaxFactory.referenceExpr(name)
        }
        return nil
    }

    private static func letBoundNamesBeforeCall(in call: FunctionCallExprSyntax) -> [String] {
        guard let block = functionBodyBlock(containing: Syntax(call)) else { return [] }
        var names: [String] = []
        for stmt in block.statements {
            if statementContains(stmt, node: Syntax(call)) { break }
            names.append(contentsOf: extractLetBoundNames(from: stmt))
        }
        return names
    }

    private static func functionBodyBlock(containing node: Syntax) -> CodeBlockSyntax? {
        var current: Syntax? = node
        while let parent = current?.parent {
            if let fn = parent.as(FunctionDeclSyntax.self), let body = fn.body {
                return body
            }
            current = parent
        }
        return nil
    }

    /// 外层 `entry retries: Int` 与内层 `entry json: [String: Any]?` 等同 label 误绑（`entry: retries`）。
    static func hasEnclosingParameterLabelCollision(
        call: FunctionCallExprSyntax,
        argumentLabel: String,
        argumentExpr: ExprSyntax
    ) -> Bool {
        guard let id = argumentExpr.as(DeclReferenceExprSyntax.self)?.baseName.text else { return false }
        guard let funcDecl = enclosingFunctionDecl(containing: Syntax(call)) else { return false }
        for param in funcDecl.signature.parameterClause.parameters {
            let extLabel = param.firstName.text
            guard extLabel != "_" else { continue }
            let intName = param.secondName?.text ?? extLabel
            if extLabel == argumentLabel, intName == id {
                return true
            }
        }
        return false
    }

    private static func enclosingFunctionDecl(containing node: Syntax) -> FunctionDeclSyntax? {
        var current: Syntax? = node
        while let parent = current?.parent {
            if let funcDecl = parent.as(FunctionDeclSyntax.self) {
                return funcDecl
            }
            current = parent
        }
        return nil
    }

    private static func extractLetBoundNames(from stmt: CodeBlockItemSyntax) -> [String] {
        var names: [String] = []
        if let guardStmt = stmt.item.as(GuardStmtSyntax.self) {
            names.append(contentsOf: letBoundNames(in: guardStmt.conditions))
        }
        if let ifExpr = stmt.item.as(IfExprSyntax.self) {
            names.append(contentsOf: letBoundNames(in: ifExpr.conditions))
        }
        if let varDecl = stmt.item.as(VariableDeclSyntax.self) {
            for binding in varDecl.bindings {
                if let pattern = binding.pattern.as(IdentifierPatternSyntax.self) {
                    names.append(pattern.identifier.text)
                }
            }
        }
        return names
    }

    private static func letBoundNames(in conditions: ConditionElementListSyntax) -> [String] {
        var names: [String] = []
        for element in conditions {
            guard let binding = element.condition.as(OptionalBindingConditionSyntax.self),
                  let pattern = binding.pattern.as(IdentifierPatternSyntax.self)
            else { continue }
            names.append(pattern.identifier.text)
        }
        return names
    }

    private static func bindingLookupNames(for param: KoParamSpec, plan: KoParamTransformPlan) -> [String] {
        var names: [String] = []
        var seen = Set<String>()
        for candidate in [param.name, param.label]
            + plan.originalParams.map(\.name)
            + plan.wrappedSourceParams.map(\.name)
        where seen.insert(candidate).inserted && candidate != "_"
        {
            names.append(candidate)
        }
        return names
    }

    /// `guard let x = … as? T` / `if let x = … as? T`：沿祖先 if/guard 与同级前置语句匹配 optional cast 类型。
    private static func recoverTypedOptionalBinding(
        from node: FunctionCallExprSyntax,
        matching param: KoParamSpec
    ) -> ExprSyntax? {
        let target = normalizedTypeToken(param.typeText)
        var current: Syntax? = Syntax(node)
        while let parent = current?.parent {
            if let ifExpr = parent.as(IfExprSyntax.self),
               let name = optionalBindingName(matchingType: target, in: ifExpr.conditions)
            {
                return KoParamSyntaxFactory.referenceExpr(name)
            }
            if let guardStmt = parent.as(GuardStmtSyntax.self),
               let name = optionalBindingName(matchingType: target, in: guardStmt.conditions)
            {
                return KoParamSyntaxFactory.referenceExpr(name)
            }
            current = parent
        }
        guard let block = innermostEnclosingCodeBlock(containing: Syntax(node)) else { return nil }
        for stmt in block.statements {
            if statementContains(stmt, node: Syntax(node)) {
                if let name = optionalBindingName(matchingType: target, in: stmt) {
                    return KoParamSyntaxFactory.referenceExpr(name)
                }
                break
            }
            if let name = optionalBindingName(matchingType: target, in: stmt) {
                return KoParamSyntaxFactory.referenceExpr(name)
            }
        }
        return nil
    }

    private static func optionalBindingName(matchingType target: String, in stmt: CodeBlockItemSyntax) -> String? {
        if let guardStmt = stmt.item.as(GuardStmtSyntax.self) {
            return optionalBindingName(matchingType: target, in: guardStmt.conditions)
        }
        if let ifExpr = stmt.item.as(IfExprSyntax.self) {
            return optionalBindingName(matchingType: target, in: ifExpr.conditions)
        }
        return nil
    }

    private static func optionalBindingName(matchingType target: String, in conditions: ConditionElementListSyntax) -> String? {
        for element in conditions {
            guard let binding = element.condition.as(OptionalBindingConditionSyntax.self),
                  let pattern = binding.pattern.as(IdentifierPatternSyntax.self)
            else { continue }
            let id = pattern.identifier.text
            guard let castType = optionalCastType(from: binding.initializer) else { continue }
            if typesRoughlyMatch(castType, target) {
                return id
            }
        }
        return nil
    }

    private static func optionalCastType(from initializer: InitializerClauseSyntax?) -> String? {
        guard let initializer else { return nil }
        return optionalCastType(in: ExprSyntax(initializer.value))
    }

    private static func optionalCastType(in expr: ExprSyntax) -> String? {
        if let cast = expr.as(AsExprSyntax.self) {
            let isOptional = cast.questionOrExclamationMark?.text == "?"
                || cast.description.contains("as?")
            guard isOptional else { return nil }
            return normalizedTypeToken(cast.type.trimmedDescription)
        }
        let text = expr.trimmedDescription
        guard let range = text.range(of: "as?") else { return nil }
        let after = text[range.upperBound...].trimmingCharacters(in: .whitespaces)
        guard !after.isEmpty else { return nil }
        let typeName = after.split(whereSeparator: { $0.isWhitespace || $0 == ")" || $0 == "{" }).first
            .map(String.init) ?? String(after)
        return normalizedTypeToken(typeName)
    }

    private static func typesRoughlyMatch(_ lhs: String, _ rhs: String) -> Bool {
        if lhs == rhs { return true }
        if lhs.contains(rhs) || rhs.contains(lhs) { return true }
        return false
    }

    static func callNeedsSync(_ call: FunctionCallExprSyntax, plan: KoParamTransformPlan) -> Bool {
        if callHasDuplicateExternalLabels(call) { return true }
        if callNeedsRenameSync(call, plan: plan) { return true }
        if callUsesLegacyExternalLabel(call, plan: plan) { return true }
        for spec in plan.params where !spec.isClosure && !spec.isUnlabeled && spec.label != spec.name {
            if !callHasLabelForSync(spec.label, orName: spec.name, in: call) {
                return true
            }
        }
        let regular = plan.params.callSiteRegularParams
        var provided = call.arguments.count
        if call.trailingClosure != nil { provided += 1 }
        if provided < regular.count { return true }
        if shouldRebuildCallByPosition(call, plan: plan) { return true }
        let bindings = KoParamCallMatcher.bindings(
            from: call,
            declarationParams: plan.params,
            trailingClosure: call.trailingClosure
        )
        for spec in regular {
            if !paramIsSatisfied(spec, in: call, bindings: bindings) {
                return true
            }
            if let arg = call.arguments.first(where: {
                guard let label = $0.label?.text else { return false }
                return matchesCallLabel(label, param: spec)
            }), shouldPatchLabeledBindingMismatch(
                expr: ExprSyntax(arg.expression),
                param: spec,
                plan: plan,
                call: call
            ) {
                return true
            }
            if let binding = bindings[spec.name],
               isSyntheticBoolLiteral(binding),
               spec.typeText.contains("Bool"),
               canRecoverBoolBinding(for: spec, from: call, originalParams: plan.originalParams)
            {
                return true
            }
        }
        if let trailing = call.trailingClosure {
            for spec in plan.params where spec.isClosure {
                if bindings[spec.name] == nil { return true }
                _ = trailing
            }
        } else {
            for spec in plan.params where spec.isTrailingClosureParam {
                if !paramIsSatisfied(spec, in: call, bindings: bindings), call.trailingClosure == nil {
                    return true
                }
            }
        }
        return false
    }

    private static func callHasDuplicateExternalLabels(_ call: FunctionCallExprSyntax) -> Bool {
        var seen = Set<String>()
        for arg in call.arguments {
            guard let label = arg.label?.text, label != "_" else { continue }
            if !seen.insert(label).inserted { return true }
        }
        return false
    }

    static func shouldRebuildCallByPosition(_ call: FunctionCallExprSyntax, plan: KoParamTransformPlan) -> Bool {
        if callHasOrphanTrailingClosure(call, plan: plan) { return true }
        if callHasMisplacedUnlabeledArgument(call, plan: plan) { return true }
        if callHasMisplacedUnlabeledByName(call, plan: plan) { return true }
        if callHasUnlabeledAgainstLabeledParams(call, plan: plan) { return true }
        if callHasWrongTypeBindings(call, plan: plan) { return true }
        if callHasUnlabeledTypeMismatch(call, plan: plan) { return true }
        if callHasForeignLabels(call, plan: plan) { return true }
        if callHasDuplicateArgumentExpressions(call) { return true }
        if callHasLabelTypeMismatch(call, plan: plan) { return true }
        let regular = plan.params.filter { !$0.isTrailingClosureParam }
        let callRegularSlots = callRegularArgumentCount(call: call, params: plan.params)
        if callRegularSlots > regular.count { return true }
        let unmatchedRegularLabels = call.arguments.filter { arg in
            guard let label = arg.label?.text, label != "_" else { return false }
            if plan.params.contains(where: { $0.isTrailingClosureParam && matchesCallLabel(label, param: $0) }) {
                return false
            }
            return !regular.contains(where: { matchesCallLabel(label, param: $0) })
        }
        if !unmatchedRegularLabels.isEmpty { return true }
        return false
    }

    private static func callHasLabelTypeMismatch(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        for argument in call.arguments {
            let expr = argument.expression
            if argument.label == nil || argument.label?.text == "_",
               let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               dictionaryArgumentNames.contains(id),
               let first = plan.params.first(where: { !$0.isClosure }),
               !expectsDictionaryType(first),
               first.name != id, !matchesCallLabel(id, param: first)
            {
                return true
            }
        }
        for argument in call.arguments {
            guard let label = argument.label?.text, label != "_" else { continue }
            guard let param = plan.params.first(where: { matchesCallLabel(label, param: $0) }) else {
                continue
            }
            let expr = argument.expression
            if expectsDictionaryType(param) {
                if expr.as(DictionaryExprSyntax.self) != nil { continue }
                if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
                   dictionaryArgumentNames.contains(id)
                {
                    continue
                }
                if expr.description.contains("ko_get"), param.label == "parameters" || param.name == "parameters" {
                    return true
                }
                if expr.as(FloatLiteralExprSyntax.self) != nil
                    || expr.as(IntegerLiteralExprSyntax.self) != nil
                    || expr.description.contains("Double(")
                {
                    return true
                }
                return true
            }
            if expr.as(StringLiteralExprSyntax.self) != nil, !isPlainStringType(param.typeText) {
                return true
            }
            if expr.as(StringLiteralExprSyntax.self) != nil, expectsDictionaryType(param) {
                return true
            }
            if expectsDataType(param),
               expr.as(IntegerLiteralExprSyntax.self) != nil || expr.as(FloatLiteralExprSyntax.self) != nil
            {
                return true
            }
            if isPlainStringType(param.typeText), !param.typeText.contains("->"),
               expr.as(ClosureExprSyntax.self) != nil
            {
                return true
            }
            if param.typeText.contains("Int"), exprLooksStringLike(ExprSyntax(expr)) {
                return true
            }
            if (param.typeText.contains("Int") || param.typeText.contains("UInt")),
               let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               plan.params.contains(where: { isPlainStringType($0.typeText) && $0.name == id })
            {
                return true
            }
            if (param.typeText.contains("UInt") || param.typeText.contains("Int")),
               expr.as(DeclReferenceExprSyntax.self) != nil,
               !isPlainStringType(param.typeText)
            {
                let id = expr.as(DeclReferenceExprSyntax.self)!.baseName.text
                if plan.params.contains(where: { isPlainStringType($0.typeText) && ($0.name == id || $0.name == "value") }) {
                    return true
                }
            }
            if (param.typeText.contains("CGFloat") || param.name == "decimal"),
               let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               plan.params.contains(where: { $0.name == id && $0.typeText.contains("[") })
            {
                return true
            }
            if param.typeText.contains("UIViewController"),
               expr.as(MemberAccessExprSyntax.self) != nil
            {
                let prop = expr.as(MemberAccessExprSyntax.self)!.declName.baseName.text
                if prop == "name" || prop == "body" { return true }
            }
            if param.typeText.contains("UIViewController"),
               expr.as(MemberAccessExprSyntax.self) != nil || expr.as(DeclReferenceExprSyntax.self)?.baseName.text == "vc"
            {
                if plan.params.contains(where: { $0.name == "body" || $0.name == "auth" }) {
                    return true
                }
            }
            if param.typeText.contains("Any") || param.name == "body",
               expr.as(DeclReferenceExprSyntax.self)?.baseName.text == "vc"
            {
                return true
            }
            if callArgumentTypeMismatch(expr: ExprSyntax(expr), param: param) {
                return true
            }
            if !expressionMatchesParamType(ExprSyntax(expr), param: param) {
                return true
            }
        }
        return false
    }

    /// 实参表达式与形参类型是否大致匹配（用于单无 label 调用对多 label 形参）。
    private static func expressionMatchesParamType(
        _ expr: ExprSyntax,
        param: KoParamSpec,
        containing: Syntax? = nil
    ) -> Bool {
        if isInvalidPlaceholderExpression(expr) { return false }
        // `expr as? T` / `as! T`（含未折叠 SequenceExpr）：按转型目标类型匹配。
        if expressionMatchesAsCast(expr, param: param) {
            return true
        }
        if isTupleBundleType(param.typeText) {
            if let tuple = expr.as(TupleExprSyntax.self) {
                return tuple.elements.count == tupleElementCount(in: param.typeText)
            }
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
                return id == param.name || id == param.label
            }
            return false
        }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text, id == param.name {
            if isScalarParamType(param.typeText) {
                return expr.as(IntegerLiteralExprSyntax.self) != nil
                    || expr.as(FloatLiteralExprSyntax.self) != nil
                    || expr.as(BooleanLiteralExprSyntax.self) != nil
            }
            return true
        }
        let type = normalizedTypeToken(param.typeText)
        if type == "Any" {
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
                return id == param.name || id == param.label
            }
            return true
        }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text, id == param.name,
           normalizedTypeToken(param.typeText) == "Any"
        {
            return true
        }
        if type.contains("Bool") {
            if expr.as(BooleanLiteralExprSyntax.self) != nil { return true }
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
                if ["visible", "port", "channel", "needsRegister", "length", "total"].contains(id) {
                    return true
                }
                if id.hasSuffix("On") || id.hasSuffix("Off") || id.hasSuffix("Flag") {
                    return true
                }
            }
            return false
        }
        // `func ko_xx(_ y: T?)`：`Type.y()` / 成员链按形参名识别（通用，非单类型硬编码）。
        if KoParamLiteralDefaults.isReferenceType(param.typeText),
           !isPlainStringType(param.typeText),
           expressionReferencesParamName(expr, param: param)
        {
            return true
        }
        if expressionMatchesReferenceLikeArgument(expr, param: param) {
            return true
        }
        if type.contains("UIViewController") {
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
                let vcNames: Set<String> = ["self", "vc", "viewController", "top", "controller", "presenter", "root"]
                return vcNames.contains(id)
            }
            return !isWrongViewControllerBinding(expr, for: param)
        }
        if type.contains("UIView"), !type.contains("UIViewController") {
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
                return id == "host" || id == param.name || id == param.label
            }
        }
        if type.contains("WKWebView") {
            return matchesDeclName(expr, anyOf: ["webView"])
        }
        if type.contains("KoWebView") {
            return matchesDeclName(expr, anyOf: ["web", "webView"])
        }
        if type.contains("ADJAttribution") {
            return matchesDeclName(expr, anyOf: ["attribution"])
        }
        if type.contains("UIGestureRecognizer") {
            return matchesDeclName(expr, anyOf: ["gestureRecognizer"])
        }
        if type.contains("SKProductsResponse") {
            return matchesDeclName(expr, anyOf: ["response"])
        }
        if type.contains("SKProductsRequest") {
            return matchesDeclName(expr, anyOf: ["request"])
        }
        if type.contains("SKPaymentQueue") {
            if matchesDeclName(expr, anyOf: ["queue"]) { return true }
            if let call = expr.as(FunctionCallExprSyntax.self),
               let member = call.calledExpression.as(MemberAccessExprSyntax.self),
               member.declName.baseName.text == "default",
               member.base?.as(DeclReferenceExprSyntax.self)?.baseName.text == "SKPaymentQueue"
            {
                return true
            }
            return false
        }
        if type.contains("SKPaymentTransaction") {
            if isArrayParamType(param.typeText) {
                return acceptsPositionalArrayExpression(expr)
            }
            if matchesDeclName(expr, anyOf: ["transaction", "t", "transactions"]) { return true }
            if let member = expr.as(MemberAccessExprSyntax.self),
               member.declName.baseName.text == "transactions"
            {
                return true
            }
            return false
        }
        if expectsDictionaryType(param) {
            if param.isInout, matchesDeclName(unwrapInOut(expr), anyOf: [param.name]) {
                return true
            }
            return expressionLooksDictionaryLike(unwrapForPositionalBinding(expr), containing: containing)
        }
        if KoParamLiteralDefaults.isReferenceType(param.typeText),
           !type.contains("String"),
           let id = unwrapForPositionalBinding(expr).as(DeclReferenceExprSyntax.self)?.baseName.text
        {
            if id == "self" || id == param.name || id == param.label { return true }
            return false
        }
        if type.contains("WKNavigation") {
            return matchesDeclName(expr, anyOf: ["navigation"])
        }
        if isPlainStringType(param.typeText) {
            return expr.as(StringLiteralExprSyntax.self) != nil || exprLooksStringLike(expr)
        }
        if type.contains("Bool") {
            return expr.as(BooleanLiteralExprSyntax.self) != nil
                || matchesDeclName(expr, anyOf: ["visible", "port", "channel", "needsRegister"])
        }
        if type.contains("Int") || type.contains("UInt") {
            return expr.as(IntegerLiteralExprSyntax.self) != nil
        }
        if type.contains("Double") || type.contains("CGFloat") {
            return expr.as(FloatLiteralExprSyntax.self) != nil
                || expr.as(IntegerLiteralExprSyntax.self) != nil
                || expr.description.contains("Double(")
        }
        if expectsDataType(param) {
            if matchesDeclName(expr, anyOf: Array(dataArgumentNames)) {
                if let containing,
                   let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text
                {
                    if let localType = localBindingTypeText(named: id, containing: containing),
                       typeTextLooksLikeData(localType)
                    {
                        return true
                    }
                    if let paramType = enclosingParameterTypeText(named: id, containing: containing),
                       typeTextLooksLikeData(paramType)
                    {
                        return true
                    }
                    if isPlainStringType(localBindingTypeText(named: id, containing: containing) ?? "")
                        || isPlainStringType(enclosingParameterTypeText(named: id, containing: containing) ?? "")
                    {
                        return false
                    }
                }
                return true
            }
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               let containing
            {
                if let localType = localBindingTypeText(named: id, containing: containing) {
                    return typeTextLooksLikeData(localType)
                }
                if let paramType = enclosingParameterTypeText(named: id, containing: containing) {
                    return typeTextLooksLikeData(paramType)
                }
            }
            return false
        }
        return false
    }

    private static func isInvalidPlaceholderExpression(_ expr: ExprSyntax) -> Bool {
        expr.as(DeclReferenceExprSyntax.self)?.baseName.text == "_"
    }

    static func acceptsCallExpression(_ expr: ExprSyntax, for param: KoParamSpec, call: FunctionCallExprSyntax? = nil) -> Bool {
        !callArgumentTypeMismatch(expr: expr, param: param, call: call)
    }

    static func acceptsCallArgument(_ expr: ExprSyntax, for param: KoParamSpec, call: FunctionCallExprSyntax? = nil) -> Bool {
        acceptsCallExpression(expr, for: param, call: call)
    }

    private static func isScalarParamType(_ typeText: String) -> Bool {
        let t = normalizedTypeToken(typeText)
        return t.contains("Int") || t.contains("UInt") || t.contains("Double")
            || t.contains("CGFloat") || t.contains("Bool")
    }

    private static func parameterTypesCompatible(source: String, target: String) -> Bool {
        let s = normalizedTypeToken(source)
        let t = normalizedTypeToken(target)
        if s == t { return true }
        if !s.isEmpty, !t.isEmpty, source.contains(t) || target.contains(s) { return true }
        return false
    }

    private static func enclosingParameterTypeText(named name: String, containing node: Syntax) -> String? {
        guard let funcDecl = enclosingFunctionDecl(containing: node) else { return nil }
        for param in funcDecl.signature.parameterClause.parameters {
            let extLabel = param.firstName.text
            let intName = param.secondName?.text ?? (extLabel == "_" ? extLabel : extLabel)
            guard intName == name || extLabel == name else { continue }
            return param.type.description.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        return nil
    }

    private static func callArgumentTypeMismatch(
        expr: ExprSyntax,
        param: KoParamSpec,
        call: FunctionCallExprSyntax? = nil
    ) -> Bool {
        if isInvalidPlaceholderExpression(expr) { return true }
        if expressionMatchesParamType(expr, param: param, containing: call.map(Syntax.init)) { return false }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text, id == param.name {
            if param.typeText.contains("Bool"),
               !param.isUnlabeled,
               param.label != "_",
               param.label != param.name
            {
                return true
            }
            if let call,
               let enclosing = enclosingParameterTypeText(named: id, containing: Syntax(call)),
               parameterTypesCompatible(source: enclosing, target: param.typeText)
            {
                return false
            }
            if isScalarParamType(param.typeText),
               expr.as(IntegerLiteralExprSyntax.self) == nil,
               expr.as(FloatLiteralExprSyntax.self) == nil,
               expr.as(BooleanLiteralExprSyntax.self) == nil
            {
                return true
            }
            return false
        }
        if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
            if expectsDictionaryType(param), dataArgumentNames.contains(id) {
                return true
            }
            if expectsDataType(param), let call {
                if let localType = localBindingTypeText(named: id, containing: Syntax(call)),
                   isPlainStringType(localType)
                {
                    return true
                }
                if let paramType = enclosingParameterTypeText(named: id, containing: Syntax(call)),
                   isPlainStringType(paramType)
                {
                    return true
                }
            }
            if param.typeText.contains("Double") || param.typeText.contains("CGFloat")
                || param.typeText.contains("Int") || param.typeText.contains("UInt")
            {
                if ["attribution", "webView", "vc", "gestureRecognizer", "response", "request", "navigation"].contains(id) {
                    return true
                }
            }
            if isPlainStringType(param.typeText), ["webView", "vc", "attribution", "gestureRecognizer", "response", "request"].contains(id) {
                return true
            }
            if param.typeText.contains("UIViewController"), id != "vc", id != "self", !param.name.contains(id) {
                if ["webView", "attribution", "gestureRecognizer", "response", "request"].contains(id) {
                    return true
                }
            }
            if param.typeText.contains("WKWebView"), id != "webView" {
                return true
            }
            if param.typeText.contains("KoWebView"), id != "web", id != "webView" {
                return true
            }
            if param.typeText.contains("ADJAttribution"), id != "attribution" {
                return true
            }
            if param.typeText.contains("SKPaymentTransaction"),
               !isArrayParamType(param.typeText),
               id != "transaction", id != "t"
            {
                return true
            }
            if !isPlainStringType(param.typeText), !param.typeText.contains("->"),
               id == "orderNo" || id == "order" || id == "uuid" || id == "goodsCode"
            {
                return true
            }
            if param.typeText.contains("Bool"), !param.isUnlabeled {
                return true
            }
        }
        if param.typeText.contains("Bool") {
            return true
        }
        if expr.as(StringLiteralExprSyntax.self) != nil,
           !isPlainStringType(param.typeText), !param.typeText.contains("->")
        {
            let t = normalizedTypeToken(param.typeText)
            if t.contains("Double") || t.contains("CGFloat") || t.contains("Int") || t.contains("UInt") {
                return true
            }
        }
        if !expressionMatchesParamType(expr, param: param) {
            return true
        }
        return false
    }

    private static func matchesDeclName(_ expr: ExprSyntax, anyOf names: [String]) -> Bool {
        guard let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text else { return false }
        return names.contains(id)
    }

    /// `func ko_xx(_ y: T?)`：`y` 变量、`Type.y()` 等按**形参名**识别成员/零参调用。
    private static func expressionReferencesParamName(_ expr: ExprSyntax, param: KoParamSpec) -> Bool {
        var names = [param.name]
        if param.label != "_", param.label != param.name {
            names.append(param.label)
        }
        for name in names where expressionReferencesMember(name, in: expr) {
            return true
        }
        return false
    }

    private static func expressionReferencesMember(_ name: String, in expr: ExprSyntax) -> Bool {
        let core = unwrapForPositionalBinding(expr)
        if let member = core.as(MemberAccessExprSyntax.self), member.declName.baseName.text == name {
            return true
        }
        if let call = core.as(FunctionCallExprSyntax.self),
           let member = call.calledExpression.as(MemberAccessExprSyntax.self),
           member.declName.baseName.text == name
        {
            return true
        }
        return false
    }

    /// 引用类型形参：成员链 / 零参工厂调用（如 `w.scrollView`、`Type.member()`），按结构匹配而非业务字段名。
    private static func expressionMatchesReferenceLikeArgument(_ expr: ExprSyntax, param: KoParamSpec) -> Bool {
        guard KoParamLiteralDefaults.isReferenceType(param.typeText),
              !isPlainStringType(param.typeText)
        else { return false }
        if isInvalidPlaceholderExpression(expr) { return false }
        let core = unwrapForPositionalBinding(expr)
        if core.as(MemberAccessExprSyntax.self) != nil { return true }
        if let call = core.as(FunctionCallExprSyntax.self),
           call.calledExpression.as(MemberAccessExprSyntax.self) != nil,
           call.arguments.isEmpty,
           call.trailingClosure == nil
        {
            return true
        }
        return false
    }

    private static func expectsDictionaryType(_ spec: KoParamSpec) -> Bool {
        if spec.isClosure || spec.typeText.contains("->") { return false }
        let t = normalizedTypeToken(spec.typeText)
        if t.contains("[String:") || t.contains("[String :") { return true }
        return t.contains("NSDictionary") || t.contains("NSMutableDictionary")
    }

    private static func expectsDataType(_ spec: KoParamSpec) -> Bool {
        let t = spec.typeText.replacingOccurrences(of: "?", with: "")
        return t == "Data" || t.hasSuffix(" Data")
    }

    static func matchesDataArgumentName(_ id: String, param: KoParamSpec) -> Bool {
        dataArgumentNames.contains(id) && expectsDataType(param)
    }

    /// `CGFloat` 等类型名含 `String` 子串，不能用 `contains("String")` 判断。
    private static func normalizedTypeToken(_ typeText: String) -> String {
        typeText
            .replacingOccurrences(of: "?", with: "")
            .replacingOccurrences(of: "@escaping ", with: "")
            .trimmingCharacters(in: .whitespaces)
    }

    private static func isPlainStringType(_ typeText: String) -> Bool {
        let t = normalizedTypeToken(typeText)
        if t.contains("[") || t.contains("->") { return false }
        return t == "String"
    }

    private static func isPlainStringParam(_ spec: KoParamSpec) -> Bool {
        isPlainStringType(spec.typeText)
    }

    private static func isArrayParam(_ spec: KoParamSpec) -> Bool {
        spec.typeText.contains("[") && !expectsDictionaryType(spec)
    }

    private static func inferDictionaryArgument(from node: FunctionCallExprSyntax) -> ExprSyntax? {
        if let parameters = node.arguments.first(where: { $0.label?.text == "parameters" }) {
            let expr = ExprSyntax(parameters.expression)
            if expressionSuppliesDictionaryValue(expr) { return expr }
        }
        for argument in node.arguments {
            let expr = ExprSyntax(argument.expression)
            if expr.as(ClosureExprSyntax.self) != nil { continue }
            if expressionSuppliesDictionaryValue(expr) { return expr }
        }
        return nil
    }

    private static func exprLooksStringLike(_ expr: ExprSyntax) -> Bool {
        if expr.as(StringLiteralExprSyntax.self) != nil { return true }
        if isSubscriptLike(expr) { return true }
        let text = expr.description
        return text.contains("\"") && text.contains("+")
    }

    /// 同一表达式重复传给多个形参（如 `media(process: config, sequence: config)`）时需重绑。
    private static func callHasDuplicateArgumentExpressions(_ call: FunctionCallExprSyntax) -> Bool {
        var seen = Set<String>()
        for argument in call.arguments {
            let key = argument.expression.description.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !key.isEmpty else { continue }
            if seen.contains(key) { return true }
            seen.insert(key)
        }
        return false
    }

    /// 首形参带外部 label，但调用以无 label 实参开头（如 `save(attr, network:)`）时需按声明顺序重排。
    /// 首参无 label 但类型与第一个常规形参不符（如 `f(data, isAuto:)` 对 `(title: Int, …, ratio data: [String: Any])`）。
    /// 有无 label 实参，但声明存在 `index:` / `enabled:` 等外部 label 形参。
    private static func callHasUnlabeledAgainstLabeledParams(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        let hasUnlabeled = call.arguments.contains { $0.label == nil || $0.label?.text == "_" }
        guard hasUnlabeled else { return false }
        // `[label, _ unlabeled, label]`：中间无 label 形参时 Swift 允许 label 与位序混用。
        if hasInteriorUnlabeledParam(in: plan.params) {
            return false
        }
        return plan.params.contains { spec in
            !spec.isClosure && spec.label != "_" && spec.label != spec.name
        }
    }

    /// 常规形参列表中，位于首尾之间的无 label / `_` 形参（增参后常见 `weight layout, _ scroll, server logic`）。
    private static func hasInteriorUnlabeledParam(in params: [KoParamSpec]) -> Bool {
        let regular = params.filter { !$0.isClosure }
        guard regular.count >= 3 else { return false }
        let lastIndex = regular.count - 1
        for (index, spec) in regular.enumerated() {
            guard index > 0, index < lastIndex else { continue }
            if spec.label == "_" || spec.isUnlabeled { return true }
        }
        return false
    }

    private static func callHasWrongTypeBindings(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        let bindings = KoParamCallMatcher.bindings(
            from: call,
            declarationParams: plan.params,
            trailingClosure: call.trailingClosure
        )
        for spec in plan.params where !spec.isClosure {
            guard let expr = bindings[spec.name] else { continue }
            if spec.typeText.contains("UIViewController"), isWrongViewControllerBinding(expr, for: spec) {
                return true
            }
            if callArgumentTypeMismatch(expr: expr, param: spec) {
                return true
            }
            if (spec.typeText.contains("CGFloat") || spec.typeText.contains("UInt") || spec.typeText.contains("Int")),
               let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               id != spec.name,
               plan.params.contains(where: { $0.name == id && $0.name != spec.name })
            {
                return true
            }
        }
        for argument in call.arguments {
            guard let label = argument.label?.text, label != "_" else { continue }
            guard let param = plan.params.first(where: { matchesCallLabel(label, param: $0) }) else { continue }
            if callArgumentTypeMismatch(expr: ExprSyntax(argument.expression), param: param) {
                return true
            }
        }
        return false
    }

    private static func callHasUnlabeledTypeMismatch(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        let regular = plan.params.filter { !$0.isTrailingClosureParam }
        for argument in call.arguments {
            guard argument.label == nil || argument.label?.text == "_" else { continue }
            let expr = unwrapInOut(ExprSyntax(argument.expression))
            if regular.contains(where: { expressionMatchesParamType(expr, param: $0) }) {
                continue
            }
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               plan.params.contains(where: { $0.name == id })
            {
                continue
            }
            if expressionLooksDictionaryLike(expr), !regular.contains(where: { expectsDictionaryType($0) }) {
                return true
            }
            if expr.as(StringLiteralExprSyntax.self) != nil,
               !regular.contains(where: { isPlainStringType($0.typeText) })
            {
                return true
            }
            if (expr.as(IntegerLiteralExprSyntax.self) != nil || expr.as(FloatLiteralExprSyntax.self) != nil),
               !regular.contains(where: {
                   $0.typeText.contains("Int") || $0.typeText.contains("UInt")
                       || $0.typeText.contains("Double") || $0.typeText.contains("CGFloat")
               })
            {
                return true
            }
            return true
        }
        return false
    }

    private static func callHasMisplacedUnlabeledArgument(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        guard let firstParam = plan.params.first(where: { !$0.isTrailingClosureParam }) else { return false }
        guard firstParam.label != "_", firstParam.label != firstParam.name else { return false }
        guard let firstArg = call.arguments.first else { return false }
        let unlabeled = firstArg.label == nil || firstArg.label?.text == "_"
        return unlabeled
    }

    /// 尾随闭包应作为 `value`/`callback` 等形参，但调用点写成了 `nil) { ... }` 形式。
    private static func callHasOrphanTrailingClosure(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        guard call.trailingClosure != nil else { return false }
        for spec in plan.params where isClosureLikeParam(spec) {
            var matched = false
            var needsTrailing = false
            for argument in call.arguments {
                let label = argument.label?.text ?? "_"
                guard matchesCallLabel(label, param: spec)
                    || (argument.label == nil && (spec.label == "_" || spec.label == spec.name))
                else { continue }
                matched = true
                if isNilLiteral(ExprSyntax(argument.expression)) {
                    needsTrailing = true
                } else if argument.expression.as(ClosureExprSyntax.self) == nil {
                    needsTrailing = false
                }
            }
            if !matched || needsTrailing { return true }
        }
        return false
    }

    static func isClosureLikeParam(_ spec: KoParamSpec) -> Bool {
        if spec.isClosure || spec.typeText.contains("->") { return true }
        if spec.name == "value", spec.typeText.contains("Any") { return true }
        return false
    }

    private static func isOptionalClosureParam(_ spec: KoParamSpec) -> Bool {
        let t = normalizedTypeToken(spec.typeText)
        return t.hasSuffix("?") && t.contains("->")
    }

    private static func isZeroArgumentClosureType(_ typeText: String) -> Bool {
        let t = normalizedTypeToken(typeText)
        let core = t.hasSuffix("?") ? String(t.dropLast()) : t
        return core.contains("() ->") || core.contains("()->")
    }

    private static func callHadNilClosureArgument(
        _ call: FunctionCallExprSyntax,
        for spec: KoParamSpec
    ) -> Bool {
        for argument in call.arguments {
            let label = argument.label?.text ?? "_"
            guard matchesCallLabel(label, param: spec) else { continue }
            return isNilLiteral(ExprSyntax(argument.expression))
        }
        return false
    }

    private static func innermostEnclosingClosure(containing node: Syntax) -> ClosureExprSyntax? {
        var current: Syntax? = node
        while let parent = current?.parent {
            if let closure = parent.as(ClosureExprSyntax.self) {
                return closure
            }
            current = parent
        }
        return nil
    }

    private static func recoverWebEvalAnimationExpression(from node: FunctionCallExprSyntax) -> ExprSyntax? {
        for argument in node.arguments {
            let expr = ExprSyntax(argument.expression)
            if expr.description.contains("+"), expr.description.contains("()") {
                return expr
            }
            if expr.description.contains("innerWebShow"), expr.description.contains("show") {
                return expr
            }
        }
        if let closure = innermostEnclosingClosure(containing: Syntax(node)) {
            let sig = closure.signature?.description ?? ""
            let body = closure.statements.description
            if sig.contains("show") || body.contains("innerWebShow") || body.contains("show ?") {
                return KoParamSyntaxFactory.parseExpr("\"innerWebShow('\" + (show ? \"1\" : \"0\") + \"');\"")
            }
        }
        guard let fn = innermostEnclosingFunction(containing: Syntax(node)) else { return nil }
        for param in fn.signature.parameterClause.parameters {
            let name = param.secondName?.text ?? param.firstName.text
            if name == "name" {
                return KoParamSyntaxFactory.parseExpr("name + \"();\"")
            }
        }
        return nil
    }

    private static func isAugmentPlaceholderLiteral(_ expr: ExprSyntax, for spec: KoParamSpec) -> Bool {
        guard let lit = expr.as(StringLiteralExprSyntax.self) else { return false }
        if spec.name == "script" || spec.label == "animation" || spec.name == "animation" {
            let text = lit.segments.description
                .replacingOccurrences(of: "\"", with: "")
                .replacingOccurrences(of: "'", with: "")
            return text.count <= 3
        }
        return false
    }

    private static func findClosureExpression(in node: FunctionCallExprSyntax) -> ExprSyntax? {
        for argument in node.arguments {
            if let closure = argument.expression.as(ClosureExprSyntax.self) {
                let expr = ExprSyntax(closure)
                if !isPlaceholderClosure(expr) { return expr }
            }
        }
        if let trailing = node.trailingClosure {
            let expr = ExprSyntax(trailing)
            if !isPlaceholderClosure(expr) { return expr }
        }
        return nil
    }

    private static func isNilLiteral(_ expr: ExprSyntax) -> Bool {
        expr.as(NilLiteralExprSyntax.self) != nil
    }

    private static func isPlaceholderClosure(_ expr: ExprSyntax) -> Bool {
        let compact = expr.description
            .replacingOccurrences(of: "\\s+", with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespacesAndNewlines)
        if compact == "{ _ in }" || compact.hasPrefix("{ _ in }") || compact.hasPrefix("{ _ in") {
            return true
        }
        if let closure = expr.as(ClosureExprSyntax.self) {
            let body = closure.statements.description.trimmingCharacters(in: .whitespacesAndNewlines)
            let sig = (closure.signature?.description ?? "")
                .replacingOccurrences(of: "\\s+", with: " ", options: .regularExpression)
            return sig.contains(" _") && body.isEmpty
        }
        return false
    }

    private static func normalizeClosureArgument(_ expr: ExprSyntax, for spec: KoParamSpec) -> ExprSyntax {
        if isNilLiteral(expr), isOptionalClosureParam(spec) {
            return KoParamSyntaxFactory.parseExpr("nil")
        }
        if isPlaceholderClosure(expr) {
            if isOptionalClosureParam(spec) {
                return KoParamSyntaxFactory.parseExpr("nil")
            }
            if isZeroArgumentClosureType(spec.typeText) {
                return KoParamSyntaxFactory.parseExpr("{ }")
            }
        }
        return expr
    }

    /// 可作为字典形参的实参（含 `ko_manualLoginParameters()`、return-wrap 的 `.0` 等；排除 `ko_get` 路径误绑）。
    private static func expressionSuppliesDictionaryValue(
        _ expr: ExprSyntax,
        containing: Syntax? = nil
    ) -> Bool {
        if expr.as(DictionaryExprSyntax.self) != nil { return true }
        if isSubscriptLike(expr) { return true }
        if isNilLiteral(expr) { return true }
        let core = unwrapForPositionalBinding(expr)
        if let id = core.as(DeclReferenceExprSyntax.self)?.baseName.text {
            if dictionaryArgumentNames.contains(id) { return true }
            if dataArgumentNames.contains(id) {
                return variableNameSuppliesDictionaryValue(id, containing: containing)
            }
        }
        if let optional = core.as(OptionalChainingExprSyntax.self) {
            return expressionSuppliesDictionaryValue(ExprSyntax(optional.expression), containing: containing)
        }
        if let tuple = core.as(TupleExprSyntax.self), tuple.elements.count == 1,
           let only = tuple.elements.first
        {
            return expressionSuppliesDictionaryValue(ExprSyntax(only.expression), containing: containing)
        }
        if let member = core.as(MemberAccessExprSyntax.self), let base = member.base {
            if let call = base.as(FunctionCallExprSyntax.self) {
                return !call.description.contains("ko_get")
            }
            if expressionSuppliesDictionaryValue(ExprSyntax(base), containing: containing) {
                return true
            }
        }
        if let call = core.as(FunctionCallExprSyntax.self) {
            return !call.description.contains("ko_get")
        }
        return false
    }

    /// `data` 等名字在 HTTP 路径常为 `Data?`，在订单路径可为 `[String: String]`；按作用域类型区分。
    private static func variableNameSuppliesDictionaryValue(_ id: String, containing: Syntax?) -> Bool {
        if dictionaryArgumentNames.contains(id) { return true }
        if let containing {
            var provedData = false
            var provedDictionary = false
            if let enclosing = enclosingParameterTypeText(named: id, containing: containing) {
                if typeTextLooksLikeData(enclosing) {
                    provedData = true
                } else if enclosing.contains("[") || enclosing.contains("Dictionary") {
                    provedDictionary = true
                }
            }
            if let localType = localBindingTypeText(named: id, containing: containing) {
                if typeTextLooksLikeData(localType) {
                    provedData = true
                } else if localType.contains("[") || localType.contains("Dictionary") {
                    provedDictionary = true
                }
            }
            if provedData { return false }
            if provedDictionary { return true }
            if isLikelyBinaryDataPayloadName(id) { return false }
        } else if isLikelyBinaryDataPayloadName(id) {
            return false
        }
        return dataArgumentNames.contains(id)
    }

    private static func typeTextLooksLikeData(_ typeText: String) -> Bool {
        let t = normalizedTypeToken(typeText)
        return t == "Data" || t.hasSuffix("Data")
    }

    private static func isLikelyBinaryDataPayloadName(_ id: String) -> Bool {
        id == "data" || id == "raw" || id == "bytes" || id == "body"
            || id == "enc" || id == "encrypted" || id == "input" || id == "payload"
    }

    private static func localBindingTypeText(named name: String, containing: Syntax) -> String? {
        guard let funcDecl = enclosingFunctionDecl(containing: containing) else { return nil }
        guard let body = funcDecl.body else { return nil }
        for stmt in body.statements {
            if statementContains(stmt, node: containing) { break }
            if let typeText = bindingTypeText(named: name, in: stmt) {
                return typeText
            }
        }
        return nil
    }

    private static func bindingTypeText(named name: String, in stmt: CodeBlockItemSyntax) -> String? {
        if let varDecl = stmt.item.as(VariableDeclSyntax.self) {
            for binding in varDecl.bindings {
                guard let pattern = binding.pattern.as(IdentifierPatternSyntax.self),
                      pattern.identifier.text == name,
                      let typeAnnotation = binding.typeAnnotation
                else { continue }
                return typeAnnotation.type.description.trimmingCharacters(in: .whitespacesAndNewlines)
            }
        }
        return nil
    }

    private static func expressionLooksDictionaryLike(_ expr: ExprSyntax, containing: Syntax? = nil) -> Bool {
        expressionSuppliesDictionaryValue(expr, containing: containing)
    }

    /// 增参后外部 label 已改名，但调用仍用旧内部名作 label（`isAuto:`→`thread`，`key:`→`language`/`range`）。
    private static func callUsesLegacyExternalLabel(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        let labelRemap = deriveLabelRemap(
            originalParams: plan.originalParams,
            currentParams: plan.params
        )
        for argument in call.arguments {
            guard let label = argument.label?.text, label != "_" else { continue }
            if plan.params.contains(where: { matchesCallLabelStrict(label, param: $0) }) {
                continue
            }
            if labelRemap[label] != nil { return true }
            if let param = plan.params.first(where: { $0.name == label }),
               param.label != label, param.label != "_"
            {
                return true
            }
            if let mapped = legacyCallLabelToCurrentLabel[label],
               plan.params.contains(where: { $0.label == mapped && $0.label != label })
            {
                return true
            }
        }
        return false
    }

    /// 增参前后同一内部名、外部 label 变化时推导映射（不硬编码具体业务名）。
    static func deriveLabelRemap(
        originalParams: [KoParamSpec],
        currentParams: [KoParamSpec]
    ) -> [String: String] {
        var map: [String: String] = [:]
        for current in currentParams where !current.isSynthetic {
            guard let orig = originalParams.first(where: { $0.name == current.name && !$0.isSynthetic }) else {
                continue
            }
            if orig.label != "_", orig.label != current.label {
                map[orig.label] = current.label
            }
        }
        return map
    }

    private static func isSyntheticBoolLiteral(_ expr: ExprSyntax) -> Bool {
        expr.as(BooleanLiteralExprSyntax.self) != nil
    }

    private static func boolBindingNamesBeforeCall(from node: FunctionCallExprSyntax) -> [String] {
        guard let block = innermostEnclosingCodeBlock(containing: Syntax(node)) else { return [] }
        var names: [String] = []
        for stmt in block.statements {
            if statementContains(stmt, node: Syntax(node)) { break }
            collectBoolGuardBindingNames(in: stmt, into: &names)
        }
        return names
    }

    private static func collectBoolGuardBindingNames(in stmt: CodeBlockItemSyntax, into names: inout [String]) {
        guard let guardStmt = stmt.item.as(GuardStmtSyntax.self) else { return }
        for element in guardStmt.conditions {
            guard let binding = element.condition.as(OptionalBindingConditionSyntax.self),
                  let pattern = binding.pattern.as(IdentifierPatternSyntax.self),
                  guardConditionLooksBool(binding)
            else { continue }
            let id = pattern.identifier.text
            if !names.contains(id) { names.append(id) }
        }
    }

    private static func guardConditionLooksBool(_ binding: OptionalBindingConditionSyntax) -> Bool {
        guard let initializer = binding.initializer else { return false }
        return initializer.value.description.contains("as? Bool")
            || initializer.value.description.contains("as! Bool")
    }

    private static func collectGuardBindingNames(in stmt: CodeBlockItemSyntax, into names: inout [String]) {
        guard let guardStmt = stmt.item.as(GuardStmtSyntax.self) else { return }
        for element in guardStmt.conditions {
            guard let binding = element.condition.as(OptionalBindingConditionSyntax.self),
                  let pattern = binding.pattern.as(IdentifierPatternSyntax.self)
            else { continue }
            let id = pattern.identifier.text
            if !names.contains(id) { names.append(id) }
        }
    }

    /// 从 `guard let x = dict["key"]` 解析 key → 绑定名（与形参名/label 无硬编码对应）。
    private static func dictKeyBindingMapBeforeCall(from node: FunctionCallExprSyntax) -> [String: String] {
        guard let block = innermostEnclosingCodeBlock(containing: Syntax(node)) else { return [:] }
        var map: [String: String] = [:]
        for stmt in block.statements {
            if statementContains(stmt, node: Syntax(node)) { break }
            guard let guardStmt = stmt.item.as(GuardStmtSyntax.self) else { continue }
            for element in guardStmt.conditions {
                guard let binding = element.condition.as(OptionalBindingConditionSyntax.self),
                      let pattern = binding.pattern.as(IdentifierPatternSyntax.self)
                else { continue }
                let bound = pattern.identifier.text
                if let key = dictionarySubscriptKey(in: ExprSyntax(binding.initializer)) {
                    map[key] = bound
                }
            }
        }
        return map
    }

    private static func dictionarySubscriptKey(in expr: ExprSyntax?) -> String? {
        guard let expr else { return nil }
        if let sub = expr.as(SubscriptCallExprSyntax.self) {
            return stringLiteralValue(ExprSyntax(sub.arguments.first?.expression))
        }
        if let seq = expr.as(SequenceExprSyntax.self) {
            for elem in seq.elements {
                if let key = dictionarySubscriptKey(in: ExprSyntax(elem)) { return key }
            }
        }
        return nil
    }

    private static func stringLiteralValue(_ expr: ExprSyntax?) -> String? {
        guard let expr else { return nil }
        if let lit = expr.as(StringLiteralExprSyntax.self) {
            return lit.representedLiteralValue ?? lit.segments.description
                .replacingOccurrences(of: "\"", with: "")
        }
        return nil
    }

    /// 同一调用前多个 `guard let x = dict["key"]` 时，按绑定名与形参内部名对齐，其余按出现顺序配对。
    private static func recoverBoolBindingMap(
        from node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> [String: ExprSyntax] {
        let boolSpecs = plan.params.filter { !$0.isClosure && $0.typeText.contains("Bool") }
        guard !boolSpecs.isEmpty else { return [:] }
        let dictMap = dictKeyBindingMapBeforeCall(from: node)
        var available: [String] = []
        for bound in dictMap.values where !available.contains(bound) {
            available.append(bound)
        }
        for bound in boolBindingNamesBeforeCall(from: node) where !available.contains(bound) {
            available.append(bound)
        }
        guard !available.isEmpty else { return [:] }
        var result: [String: ExprSyntax] = [:]
        var leftoverSpecs: [KoParamSpec] = []
        for spec in boolSpecs {
            if available.contains(spec.name) {
                result[spec.name] = KoParamSyntaxFactory.referenceExpr(spec.name)
                available.removeAll { $0 == spec.name }
            } else {
                leftoverSpecs.append(spec)
            }
        }
        for (spec, bound) in zip(leftoverSpecs, available) {
            result[spec.name] = KoParamSyntaxFactory.referenceExpr(bound)
        }
        return result
    }

    private static func recoverBoolBindingExpression(
        for spec: KoParamSpec,
        from node: FunctionCallExprSyntax,
        usedBindings: inout Set<String>,
        originalParams: [KoParamSpec] = [],
        boolMap: [String: ExprSyntax] = [:]
    ) -> ExprSyntax? {
        if let expr = boolMap[spec.name] {
            let id = expr.description.trimmingCharacters(in: .whitespacesAndNewlines)
            usedBindings.insert(id)
            return expr
        }
        // 合成参数的外部 label 来自名称池（如 retry），不能拿来匹配同名局部变量；
        // 否则会把 `let retry = { ... }` 误绑到 Bool 形参。
        let names: [String]
        if spec.isSynthetic {
            names = [spec.name].filter { $0 != "_" }
        } else {
            names = [spec.name, spec.label].filter { $0 != "_" }
        }
        if let local = recoverLocalDeclReference(from: node, names: names) {
            let id = local.description.trimmingCharacters(in: .whitespacesAndNewlines)
            if !isClosureValuedLocalBinding(from: node, name: id) {
                usedBindings.insert(id)
                return local
            }
        }
        let dictMap = dictKeyBindingMapBeforeCall(from: node)
        for key in names {
            if let bound = dictMap[key], !usedBindings.contains(bound) {
                usedBindings.insert(bound)
                return KoParamSyntaxFactory.referenceExpr(bound)
            }
        }
        if let orig = originalParams.first(where: { $0.name == spec.name && !$0.isSynthetic }) {
            for key in [orig.label, orig.name] where key != "_" {
                if let bound = dictMap[key], !usedBindings.contains(bound) {
                    usedBindings.insert(bound)
                    return KoParamSyntaxFactory.referenceExpr(bound)
                }
            }
        }
        if let bound = dictMap.values.first(where: { $0 == spec.name && !usedBindings.contains($0) }) {
            usedBindings.insert(bound)
            return KoParamSyntaxFactory.referenceExpr(bound)
        }
        let remainingGuards = boolBindingNamesBeforeCall(from: node).filter { !usedBindings.contains($0) }
        if let bound = remainingGuards.first(where: { $0 == spec.name }) {
            usedBindings.insert(bound)
            return KoParamSyntaxFactory.referenceExpr(bound)
        }
        let unusedDictBindings = dictMap.values.filter { !usedBindings.contains($0) }
        if unusedDictBindings.count == 1, spec.typeText.contains("Bool") {
            let bound = unusedDictBindings[0]
            usedBindings.insert(bound)
            return KoParamSyntaxFactory.referenceExpr(bound)
        }
        if remainingGuards.count == 1, spec.typeText.contains("Bool") {
            usedBindings.insert(remainingGuards[0])
            return KoParamSyntaxFactory.referenceExpr(remainingGuards[0])
        }
        return nil
    }

    /// `let retry = { ... }` / 显式闭包类型绑定，不能当作 Bool 实参恢复源。
    private static func isClosureValuedLocalBinding(
        from node: FunctionCallExprSyntax,
        name: String
    ) -> Bool {
        guard let block = innermostEnclosingCodeBlock(containing: Syntax(node)) else { return false }
        let escaped = NSRegularExpression.escapedPattern(for: name)
        let patterns = [
            #"\b(let|var)\s+\#(escaped)\s*(?::[^=]*)?=\s*\{"#,
            #"\b(let|var)\s+\#(escaped)\s*:\s*[^=\n]*->\s*"#,
        ]
        for stmt in block.statements {
            if statementContains(stmt, node: Syntax(node)) { break }
            let text = stmt.description
            for pattern in patterns {
                if text.range(of: pattern, options: .regularExpression) != nil {
                    return true
                }
            }
        }
        return false
    }

    /// 调用点已通过外部 label 明确传入该实参（如 `enable: enableOn`），不应按形参内部名做 Bool 恢复。
    static func callHasAuthoritativeLabeledBinding(
        bound: ExprSyntax,
        for spec: KoParamSpec,
        in call: FunctionCallExprSyntax,
        labelRemap: [String: String] = [:]
    ) -> Bool {
        let boundText = bound.description.trimmingCharacters(in: .whitespacesAndNewlines)
        for argument in call.arguments {
            guard let label = argument.label?.text, label != "_" else { continue }
            guard matchesCallLabel(label, param: spec, labelRemap: labelRemap) else { continue }
            let expr = unwrapInOut(ExprSyntax(argument.expression))
            if expr.description.trimmingCharacters(in: .whitespacesAndNewlines) == boundText {
                return true
            }
        }
        return false
    }

    /// `returnData: key` 等：label 虽匹配，但实参变量名更像 String/字典来源，不应视为权威 Bool 绑定。
    private static func isLikelyNonBoolVariableReference(
        _ expr: ExprSyntax,
        in call: FunctionCallExprSyntax
    ) -> Bool {
        guard let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text else { return false }
        if dictionaryArgumentNames.contains(id) || dataArgumentNames.contains(id) { return true }
        if ["key", "orderNo", "order", "uuid", "goodsCode", "value"].contains(id) { return true }
        guard let funcDecl = enclosingFunctionDecl(containing: Syntax(call)) else { return false }
        for param in funcDecl.signature.parameterClause.parameters {
            let extLabel = param.firstName.text
            let intName = param.secondName?.text ?? (extLabel == "_" ? nil : extLabel) ?? extLabel
            guard intName == id || extLabel == id else { continue }
            let typeText = param.type.description
            if typeText.contains("String") || typeText.contains("[String") || typeText.contains("[Any") {
                return true
            }
        }
        return false
    }

    /// `mapMappedCall`：binder 已绑定的 forward 直接返回；仅缺失时从作用域恢复（如闭包外的 `web`）。
    static func resolveForwardedArgument(
        originalName: String,
        targetSpec: KoParamSpec,
        call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        labelRemap: [String: String],
        bound: ExprSyntax?
    ) -> ExprSyntax? {
        if let bound,
           isSubscriptLike(unwrapForPositionalBinding(bound))
        {
            return bound
        }
        if let subs = targetsSubscriptExpression(
            forOriginalName: originalName,
            targetSpec: targetSpec,
            originalParams: plan.originalParams,
            from: call
        ), bound == nil || !KoParamCallArgumentBuilder.acceptsCallExpression(bound!, for: targetSpec)
        {
            return subs
        }
        if let bound {
            return bound
        }
        var usedBindings = Set<String>()
        if let origSpec = plan.originalParams.first(where: { $0.name == originalName }),
           let recovered = recoverArgumentExpression(
               for: origSpec,
               from: call,
               plan: plan,
               labelRemap: labelRemap,
               usedBindings: &usedBindings
           ),
           acceptsRecoveredReference(recovered, for: targetSpec)
        {
            return recovered
        }
        if let recovered = recoverArgumentExpression(
            for: targetSpec,
            from: call,
            plan: plan,
            labelRemap: labelRemap,
            usedBindings: &usedBindings
        ),
           acceptsRecoveredReference(recovered, for: targetSpec)
        {
            return recovered
        }
        for name in bindingLookupNames(for: targetSpec, plan: plan) {
            if let local = recoverLocalDeclReference(from: call, names: [name]),
               acceptsRecoveredReference(local, for: targetSpec)
            {
                return local
            }
        }
        if let local = recoverLocalDeclReference(from: call, names: [originalName]),
           acceptsRecoveredReference(local, for: targetSpec)
        {
            return local
        }
        return nil
    }

    /// 从已有实参、guard 局部绑定、dict key 映射等恢复调用表达式。
    private static func recoverArgumentExpression(
        for spec: KoParamSpec,
        from node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        labelRemap: [String: String],
        usedBindings: inout Set<String>
    ) -> ExprSyntax? {
        let boolMap = recoverBoolBindingMap(from: node, plan: plan)
        for argument in node.arguments {
            guard let label = argument.label?.text else { continue }
            guard matchesCallLabel(label, param: spec, labelRemap: labelRemap) else { continue }
            let raw = ExprSyntax(argument.expression)
            if isSyntheticBoolLiteral(raw), spec.typeText.contains("Bool"),
               let recovered = recoverBoolBindingExpression(
                   for: spec,
                   from: node,
                   usedBindings: &usedBindings,
                   originalParams: plan.originalParams,
                   boolMap: boolMap
               )
            {
                return recovered
            }
            return raw
        }
        if let recovered = recoverExpression(for: spec, from: node)
            ?? recoverEnclosingFunctionParameter(for: spec, from: node)
        {
            return recovered
        }
        if spec.typeText.contains("Bool") {
            return recoverBoolBindingExpression(
                for: spec,
                from: node,
                usedBindings: &usedBindings,
                originalParams: plan.originalParams,
                boolMap: boolMap
            )
        }
        return recoverLocalDeclReference(from: node, names: [spec.name, spec.label])
    }

    private static func resolveMissingOrRecoveredExpression(
        for spec: KoParamSpec,
        from node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        labelRemap: [String: String],
        usedBindings: inout Set<String>
    ) -> ExprSyntax? {
        if let recovered = recoverArgumentExpression(
            for: spec,
            from: node,
            plan: plan,
            labelRemap: labelRemap,
            usedBindings: &usedBindings
        ) {
            return recovered
        }
        if let fill = missingArgExpression(for: spec, plan: plan),
           isSyntheticBoolLiteral(fill),
           spec.typeText.contains("Bool"),
           let recovered = recoverBoolBindingExpression(
               for: spec,
               from: node,
               usedBindings: &usedBindings,
               originalParams: plan.originalParams,
               boolMap: recoverBoolBindingMap(from: node, plan: plan)
           )
        {
            return recovered
        }
        return missingArgExpression(for: spec, plan: plan)
    }

    private static func canRecoverBoolBinding(
        for spec: KoParamSpec,
        from node: FunctionCallExprSyntax,
        originalParams: [KoParamSpec]
    ) -> Bool {
        var used: Set<String> = []
        return recoverBoolBindingExpression(
            for: spec,
            from: node,
            usedBindings: &used,
            originalParams: originalParams
        ) != nil
    }

    /// 在同函数体/闭包内、调用语句之前查找已声明的局部名（含外层函数里闭包之前的 `let web`）。
    private static func recoverLocalDeclReference(
        from node: FunctionCallExprSyntax,
        names: [String]
    ) -> ExprSyntax? {
        var current: Syntax? = Syntax(node)
        while let parent = current?.parent {
            if let block = parent.as(CodeBlockSyntax.self) {
                if let found = recoverLocalDeclReference(in: block, before: node, names: names) {
                    return found
                }
            }
            current = parent
        }
        if let bound = recoverEnclosingOptionalBinding(from: node, names: names) {
            return bound
        }
        return nil
    }

    private static func recoverEnclosingOptionalBinding(
        from node: FunctionCallExprSyntax,
        names: [String]
    ) -> ExprSyntax? {
        var current: Syntax? = Syntax(node)
        while let parent = current?.parent {
            if let ifExpr = parent.as(IfExprSyntax.self) {
                if isContainedInIfElse(Syntax(node), ifExpr: ifExpr) {
                    return nil
                }
                if let id = optionalBindingName(in: ifExpr.conditions, names: names) {
                    return KoParamSyntaxFactory.referenceExpr(id)
                }
            }
            if let guardStmt = parent.as(GuardStmtSyntax.self) {
                if isContainedIn(Syntax(node), ancestor: guardStmt.body) {
                    return nil
                }
                if let id = optionalBindingName(in: guardStmt.conditions, names: names) {
                    return KoParamSyntaxFactory.referenceExpr(id)
                }
            }
            current = parent
        }
        return nil
    }

    private static func isContainedIn(_ node: Syntax, ancestor: some SyntaxProtocol) -> Bool {
        var current: Syntax? = node
        while let parent = current?.parent {
            if parent.id == ancestor.id { return true }
            current = parent
        }
        return false
    }

    private static func isContainedInIfElse(_ node: Syntax, ifExpr: IfExprSyntax) -> Bool {
        guard let elseBody = ifExpr.elseBody else { return false }
        switch elseBody {
        case .ifExpr(let nested):
            return isContainedIn(node, ancestor: nested) || isContainedInIfElse(node, ifExpr: nested)
        case .codeBlock(let block):
            return isContainedIn(node, ancestor: block)
        }
    }

    private static func optionalBindingName(
        in conditions: ConditionElementListSyntax,
        names: [String]
    ) -> String? {
        for element in conditions {
            guard let binding = element.condition.as(OptionalBindingConditionSyntax.self),
                  let pattern = binding.pattern.as(IdentifierPatternSyntax.self)
            else { continue }
            let id = pattern.identifier.text
            if names.contains(id) { return id }
        }
        return nil
    }

    private static func recoverLocalDeclReference(
        in block: CodeBlockSyntax,
        before node: FunctionCallExprSyntax,
        names: [String]
    ) -> ExprSyntax? {
        for stmt in block.statements {
            if statementContains(stmt, node: Syntax(node)) { break }
            if let bound = patternBindingName(in: stmt, names: names) {
                return KoParamSyntaxFactory.referenceExpr(bound)
            }
            let text = stmt.description
            for name in names where localBindingStatement(text, name: name) {
                return KoParamSyntaxFactory.referenceExpr(name)
            }
        }
        return nil
    }

    private static func patternBindingName(in stmt: CodeBlockItemSyntax, names: [String]) -> String? {
        if let guardStmt = stmt.item.as(GuardStmtSyntax.self) {
            for element in guardStmt.conditions {
                guard let binding = element.condition.as(OptionalBindingConditionSyntax.self),
                      let pattern = binding.pattern.as(IdentifierPatternSyntax.self)
                else { continue }
                let id = pattern.identifier.text
                if names.contains(id) { return id }
            }
        }
        if let ifExpr = stmt.item.as(IfExprSyntax.self) {
            for element in ifExpr.conditions {
                guard let binding = element.condition.as(OptionalBindingConditionSyntax.self),
                      let pattern = binding.pattern.as(IdentifierPatternSyntax.self)
                else { continue }
                let id = pattern.identifier.text
                if names.contains(id) { return id }
            }
        }
        return nil
    }

    private static func innermostEnclosingCodeBlock(containing node: Syntax) -> CodeBlockSyntax? {
        var current: Syntax? = node
        while let parent = current?.parent {
            if let block = parent.as(CodeBlockSyntax.self) {
                return block
            }
            current = parent
        }
        return nil
    }

    private static func localBindingStatement(_ text: String, name: String) -> Bool {
        let escaped = NSRegularExpression.escapedPattern(for: name)
        let patterns = [
            #"\b(let|var)\s+\#(escaped)\b"#,
            #"\bguard\s+let\s+\#(escaped)\b"#,
        ]
        for pattern in patterns where text.range(of: pattern, options: .regularExpression) != nil {
            return true
        }
        if text.contains(" \(name) ="), text.contains("UIViewController") { return true }
        return false
    }

    /// Host facade 转发：用外层 `func ko_foo(_ body: …)` 的形参名填 holder 调用（如 `body, button: position`）。
    private static func recoverEnclosingFunctionParameter(
        for spec: KoParamSpec,
        from node: FunctionCallExprSyntax
    ) -> ExprSyntax? {
        guard let fn = innermostEnclosingFunction(containing: Syntax(node)) else { return nil }
        for param in fn.signature.parameterClause.parameters {
            let externalLabel = param.firstName.text
            let internalName = param.secondName?.text ?? param.firstName.text
            if internalName == spec.name || internalName == spec.label
                || (externalLabel != "_" && externalLabel == spec.label)
            {
                let ref = KoParamSyntaxFactory.referenceExpr(internalName)
                if acceptsCallExpression(ref, for: spec, call: node) {
                    return ref
                }
            }
        }
        if spec.typeText.contains("UIViewController") {
            for param in fn.signature.parameterClause.parameters {
                let internalName = param.secondName?.text ?? param.firstName.text
                if param.type.description.contains("UIViewController") {
                    return KoParamSyntaxFactory.referenceExpr(internalName)
                }
            }
        }
        return nil
    }

    private static func innermostEnclosingFunction(containing node: Syntax) -> FunctionDeclSyntax? {
        var current: Syntax? = node
        while let parent = current?.parent {
            if let fn = parent.as(FunctionDeclSyntax.self) {
                return fn
            }
            current = parent
        }
        return nil
    }

    private static func statementContains(_ stmt: CodeBlockItemSyntax, node: Syntax) -> Bool {
        let nodePos = node.positionAfterSkippingLeadingTrivia
        let stmtStart = stmt.positionAfterSkippingLeadingTrivia
        let stmtEnd = stmt.endPosition
        return stmtStart <= nodePos && nodePos < stmtEnd
    }

    private static func isSubscriptLike(_ expr: ExprSyntax) -> Bool {
        if expr.as(SubscriptCallExprSyntax.self) != nil { return true }
        return expr.description.contains("[")
    }

    private static func isWrongViewControllerBinding(_ expr: ExprSyntax, for spec: KoParamSpec) -> Bool {
        guard spec.typeText.contains("UIViewController") else { return false }
        if let member = expr.as(MemberAccessExprSyntax.self) {
            let prop = member.declName.baseName.text
            if prop == "name" || prop == "body" || prop == "host" || prop == "webView" { return true }
        }
        if expr.as(StringLiteralExprSyntax.self) != nil { return true }
        return false
    }

    /// 从误绑 label 或无 label 队列中找回路径/字典等实参（如 `ko_post` 闭包占位了 `_ path:`）。
    private static func recoverExpression(
        for spec: KoParamSpec,
        from node: FunctionCallExprSyntax
    ) -> ExprSyntax? {
        if spec.label == "index" || spec.name == "string" || spec.typeText.contains("String?") {
            for argument in node.arguments {
                let expr = ExprSyntax(argument.expression)
                if isSubscriptLike(expr) { return expr }
                if expr.as(DeclReferenceExprSyntax.self) != nil { return expr }
            }
        }
        if spec.typeText.contains("UIViewController") {
            if let vc = recoverLocalDeclReference(from: node, names: ["vc", "viewController"])
                ?? recoverEnclosingFunctionParameter(for: spec, from: node)
            {
                return vc
            }
        }
        if spec.typeText.contains("KoWebView") || spec.typeText.contains("WKWebView") {
            if let web = recoverLocalDeclReference(from: node, names: ["web", "webView"]) {
                return web
            }
        }
        if spec.typeText.contains("WKUserContentController") {
            if let ucc = recoverEnclosingFunctionParameter(for: spec, from: node) {
                return ucc
            }
            for name in ["controller", "ucc", "userContentController"] {
                if let local = recoverLocalDeclReference(from: node, names: [name]) {
                    return local
                }
            }
        }
        if spec.typeText.contains("SKPaymentTransaction") {
            if let tx = recoverLocalDeclReference(from: node, names: ["transaction", "t"]) {
                return tx
            }
        }
        if spec.typeText.contains("SKProductsRequest") {
            if let req = recoverLocalDeclReference(from: node, names: ["request"]) {
                return req
            }
        }
        if spec.typeText.contains("SKProductsResponse") {
            if let res = recoverLocalDeclReference(from: node, names: ["response"]) {
                return res
            }
        }
        if spec.name == "path" || spec.label == "path" || (spec.label == "_" && isPlainStringType(spec.typeText)) {
            if let misplaced = node.arguments.first(where: { $0.label?.text == "parameters" }) {
                let expr = ExprSyntax(misplaced.expression)
                if expr.description.contains("path_") || expr.as(StringLiteralExprSyntax.self) != nil {
                    return expr
                }
            }
            for argument in node.arguments {
                let expr = ExprSyntax(argument.expression)
                if expr.description.contains("path_") { return expr }
            }
        }
        if expectsDictionaryType(spec) {
            for argument in node.arguments {
                guard let label = argument.label?.text, label != "_" else { continue }
                guard matchesCallLabel(label, param: spec) else { continue }
                let expr = ExprSyntax(argument.expression)
                if expr.as(ClosureExprSyntax.self) != nil { continue }
                if expressionSuppliesDictionaryValue(expr) { return expr }
            }
            for argument in node.arguments {
                let expr = ExprSyntax(argument.expression)
                if expr.as(ClosureExprSyntax.self) != nil { continue }
                if expressionSuppliesDictionaryValue(expr) { return expr }
            }
        }
        return nil
    }

    /// 无 label 实参顺序与形参名不一致（如 `f(transaction, orderNo)` 对 `(_ orderNo:, detail transaction:)`）。
    /// regroup 路由后：实参变量名与声明位序不一致（含 `&map` 等 inout 引用）。
    static func callHasMisplacedUnlabeledByName(
        _ call: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        let regular = plan.params.filter { !$0.isClosure }
        let unlabeled = call.arguments.compactMap { arg -> ExprSyntax? in
            if let label = arg.label?.text, label != "_" { return nil }
            return ExprSyntax(arg.expression)
        }
        guard unlabeled.count >= 2, unlabeled.count == regular.count else { return false }
        for (index, expr) in unlabeled.enumerated() {
            let unwrapped = unwrapInOut(ExprSyntax(expr))
            guard let id = unwrapped.as(DeclReferenceExprSyntax.self)?.baseName.text else { continue }
            guard index < regular.count else { continue }
            if regular[index].name != id, regular.contains(where: { $0.name == id }) {
                return true
            }
        }
        return false
    }

    static func callHasForeignLabels(_ call: FunctionCallExprSyntax, plan: KoParamTransformPlan) -> Bool {
        for argument in call.arguments {
            guard let label = argument.label?.text, label != "_" else { continue }
            guard let param = plan.params.first(where: { matchesCallLabel(label, param: $0) }) else {
                return true
            }
            if param.label != "_" && label != param.label {
                return true
            }
        }
        return false
    }

    /// 少量历史固定改名（仅 regroup 路由文本补丁仍可能引用）；业务形参 label 变化用 `deriveLabelRemap`。
    static let legacyCallLabelToCurrentLabel: [String: String] = [
        "from": "service",
        "on": "service",
    ]

    /// 调用点 label 是否可绑定到形参（禁止仅用内部名充当外部 label，如 `data:` 对 `typeName data:`）。
    static func matchesCallLabel(
        _ label: String,
        param: KoParamSpec,
        labelRemap: [String: String] = [:],
        siblingParams: [KoParamSpec] = []
    ) -> Bool {
        let label = normalizeExternalLabel(label)
        let paramLabel = normalizeExternalLabel(param.label)
        if paramLabel == label { return true }
        if paramLabel == "_" && param.name == label {
            if externalLabelOccupied(label, among: siblingParams) { return false }
            return true
        }
        if paramLabel == param.name && param.name == label { return true }
        // 外部 label 已改名时，旧内部名作 label（`isAuto:`）不能绑到新形参（`wrapper isAuto`）。
        if param.name == label {
            if externalLabelOccupied(label, among: siblingParams) { return false }
            return paramLabel == "_" || paramLabel == param.name || param.isUnlabeled
        }
        if let mapped = labelRemap[label], normalizeExternalLabel(mapped) == paramLabel { return true }
        if let mapped = legacyCallLabelToCurrentLabel[label], normalizeExternalLabel(mapped) == paramLabel { return true }
        return false
    }

    /// 同一方法内优先按外部 label 精确匹配（避免 `order:` 误绑 `_ order` 而非 `order uuid`）。
    static func resolveLabeledParam(
        label: String,
        in regular: [KoParamSpec],
        expression: ExprSyntax? = nil,
        plan: KoParamTransformPlan? = nil,
        labelRemap: [String: String] = [:]
    ) -> KoParamSpec? {
        let normalized = normalizeExternalLabel(label)
        let candidates = regular.filter { candidate in
            if let plan {
                return matchesRenameCallLabel(
                    label,
                    originalParam: candidate,
                    plan: plan,
                    labelRemap: labelRemap
                )
            }
            return matchesCallLabel(
                label,
                param: candidate,
                labelRemap: labelRemap,
                siblingParams: regular
            )
        }
        // 外部 label 精确命中优先于「label == 另一形参内部名」的宽匹配 + 类型启发式。
        // 例：`body name: String` + `command body: Any`，调用 `body: message.name` 必须绑到 name。
        if candidates.count > 1 {
            if let exactLabel = candidates.first(where: {
                normalizeExternalLabel($0.label) == normalized && normalized != "_"
            }) {
                return exactLabel
            }
            if let plan,
               let currentExact = candidates.first(where: { orig in
                   guard let current = plan.params.first(where: { $0.name == orig.name && !$0.isSynthetic })
                   else { return false }
                   return normalizeExternalLabel(current.label) == normalized && normalized != "_"
               })
            {
                return currentExact
            }
        }
        if candidates.count > 1, let expression {
            if let typed = candidates.first(where: { acceptsCallExpression(expression, for: $0) }) {
                return typed
            }
            if expression.as(ClosureExprSyntax.self) != nil,
               let closure = candidates.first(where: \.isClosure)
            {
                return closure
            }
            if expression.as(DeclReferenceExprSyntax.self) != nil,
               let closure = candidates.first(where: \.isClosure)
            {
                return closure
            }
        }
        if let plan {
            // 调用点仍用旧外部 label（如 `order:`）时，优先绑原声明同名 label 的形参，
            // 避免 rename 后新占用 `order` label 的 `goodsCode` 抢走 `[String]? order` 的实参。
            if let legacy = candidates.first(where: { orig in
                let origLabel = normalizeExternalLabel(orig.label)
                return origLabel != "_" && origLabel == normalized
            }) {
                return legacy
            }
            if let exact = candidates.first(where: { orig in
                guard let current = plan.params.first(where: { $0.name == orig.name && !$0.isSynthetic }) else {
                    return false
                }
                return normalizeExternalLabel(current.label) == normalized
            }) {
                return exact
            }
        } else if let exact = candidates.first(where: { normalizeExternalLabel($0.label) == normalized }) {
            return exact
        }
        if let expression, let only = candidates.first {
            if acceptsCallExpression(expression, for: only) {
                return only
            }
            return nil
        }
        return candidates.first
    }

    private static func externalLabelOccupied(_ label: String, among siblings: [KoParamSpec]) -> Bool {
        let normalized = normalizeExternalLabel(label)
        return siblings.contains { !$0.isClosure && normalizeExternalLabel($0.label) == normalized }
    }

    /// 调用点常见字典实参名（与形参内部名 `dict` 等不必相同）。
    static let dictionaryArgumentNames: Set<String> = [
        "params", "param", "parameters", "dict", "bag", "risk", "map", "order",
    ]

    static let dataArgumentNames: Set<String> = [
        "input", "data", "payload", "json", "enc", "body", "encrypted", "raw", "bytes",
    ]

    static func matchesDictionaryArgumentName(_ id: String, param: KoParamSpec) -> Bool {
        dictionaryArgumentNames.contains(id) && expectsDictionaryType(param)
    }

    /// 调用点 label 与声明不一致或实参过多时，按 label/无 label 规则重绑并丢弃多余实参。
    private static func rebuildCallFixingLabelTypes(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        let labelRemap = deriveLabelRemap(originalParams: plan.originalParams, currentParams: plan.params)
        var usedBindings = Set<String>()
        let boolBindingMap = recoverBoolBindingMap(from: node, plan: plan)
        var explicitArgs: [LabeledExprSyntax] = []
        var trailingClosure = node.trailingClosure
        for spec in plan.params {
            if isClosureLikeParam(spec) {
                if let trailing = trailingClosure {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(for: spec, expression: ExprSyntax(trailing))
                    )
                    trailingClosure = nil
                } else if let closure = findClosureExpression(in: node) {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: normalizeClosureArgument(closure, for: spec)
                        )
                    )
                } else if let misbound = node.arguments.first(where: { argument in
                    guard let label = argument.label?.text else { return false }
                    return matchesCallLabel(label, param: spec, labelRemap: labelRemap)
                })?.expression,
                    callArgumentTypeMismatch(expr: ExprSyntax(misbound), param: spec),
                    !(spec.typeText.contains("Bool") && boolBindingMap[spec.name] != nil)
                {
                    let expr: ExprSyntax
                    if spec.typeText.contains("inout") {
                        expr = KoParamSyntaxFactory.parseExpr("{ m in }")
                    } else if isOptionalClosureParam(spec) {
                        expr = KoParamSyntaxFactory.parseExpr("nil")
                    } else {
                        expr = closureForwardExpression(
                            for: spec,
                            plan: plan,
                            bindings: KoParamCallMatcher.bindings(
                                from: node,
                                declarationParams: plan.params,
                                trailingClosure: node.trailingClosure
                            )
                        )
                    }
                    explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                } else if callHadNilClosureArgument(node, for: spec)
                    || (isOptionalClosureParam(spec) && findClosureExpression(in: node) == nil)
                {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: KoParamSyntaxFactory.parseExpr("nil")
                        )
                    )
                }
                continue
            }
            let expr: ExprSyntax
            if let arg = node.arguments.first(where: { argument in
                guard let label = argument.label?.text else { return spec.label == "_" }
                return matchesCallLabel(label, param: spec, labelRemap: labelRemap)
            }) {
                let raw = ExprSyntax(arg.expression)
                if isAugmentPlaceholderLiteral(raw, for: spec),
                   let recovered = recoverWebEvalAnimationExpression(from: node)
                {
                    expr = recovered
                } else if spec.typeText.contains("Bool"),
                          isSyntheticBoolLiteral(raw) || callArgumentTypeMismatch(expr: raw, param: spec, call: node),
                          let recovered = recoverEnclosingFunctionParameter(for: spec, from: node)
                              ?? boolBindingMap[spec.name]
                              ?? recoverBoolBindingExpression(
                                  for: spec,
                                  from: node,
                                  usedBindings: &usedBindings,
                                  originalParams: plan.originalParams,
                                  boolMap: boolBindingMap
                              )
                {
                    expr = recovered
                } else if callArgumentTypeMismatch(expr: raw, param: spec, call: node),
                   let fill = missingArgExpression(for: spec, plan: plan)
                {
                    expr = fill
                } else {
                    expr = raw
                }
            } else if let recovered = boolBindingMap[spec.name]
                ?? recoverExpression(for: spec, from: node)
                ?? recoverEnclosingFunctionParameter(for: spec, from: node)
                ?? recoverLocalDeclReference(from: node, names: [spec.name, spec.label])
            {
                expr = recovered
            } else if (spec.name == "script" || spec.label == "animation"),
                      let recovered = recoverWebEvalAnimationExpression(from: node)
            {
                expr = recovered
            } else if let resolved = resolveMissingOrRecoveredExpression(
                for: spec,
                from: node,
                plan: plan,
                labelRemap: labelRemap,
                usedBindings: &usedBindings
            ) {
                expr = resolved
            } else if let fill = missingArgExpression(for: spec, plan: plan) {
                expr = fill
            } else {
                continue
            }
            explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
        }
        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        var result = node.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if result.leftParen == nil, !explicitArgs.isEmpty {
            result = result.with(\.leftParen, .leftParenToken()).with(\.rightParen, .rightParenToken())
        }
        return result.with(\.trailingClosure, trailingClosure)
    }

    private static func rebuildCallByArgumentOrder(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        if let wrapped = rebuildDictionaryBundleCall(node, plan: plan) {
            return wrapped
        }
        if callHasLabelTypeMismatch(node, plan: plan) {
            return rebuildCallFixingLabelTypes(node, plan: plan)
        }
        if callUsesLegacyExternalLabel(node, plan: plan) {
            return rebuildLegacyLabelCall(node, plan: plan)
        }
        if callNeedsRenameSync(node, plan: plan) {
            return rebuildLegacyLabelCall(node, plan: plan)
        }
        let regularParams = plan.params.filter { !$0.isClosure }
        let unlabeledOnly = node.arguments.compactMap { arg -> ExprSyntax? in
            if let label = arg.label?.text, label != "_" { return nil }
            return ExprSyntax(arg.expression)
        }
        let onlyUnlabeledArgs = node.arguments.allSatisfy { $0.label == nil || $0.label?.text == "_" }
        if onlyUnlabeledArgs,
           !unlabeledOnly.isEmpty,
           callHasUnlabeledAgainstLabeledParams(node, plan: plan)
        {
            return rebuildCallWithMandatoryLabels(node, plan: plan, unlabeledExprs: unlabeledOnly)
        }
        if onlyUnlabeledArgs,
           !unlabeledOnly.isEmpty,
           unlabeledOnly.count < regularParams.count
        {
            return rebuildCallWithMandatoryLabels(node, plan: plan, unlabeledExprs: unlabeledOnly)
        }
        let labelRemap = deriveLabelRemap(originalParams: plan.originalParams, currentParams: plan.params)
        var usedBindings = Set<String>()
        let boolBindingMap = recoverBoolBindingMap(from: node, plan: plan)
        var bindings = rebuildBindings(from: node, plan: plan)
        for spec in plan.params where !spec.isClosure && spec.typeText.contains("Bool") {
            if let expr = boolBindingMap[spec.name] {
                bindings[spec.name] = expr
            }
        }
        let boolGuardNames = Set(boolBindingNamesBeforeCall(from: node))
        for spec in plan.params where !spec.isClosure {
            guard let expr = bindings[spec.name] else { continue }
            if spec.typeText.contains("UIViewController"), isWrongViewControllerBinding(expr, for: spec) {
                bindings.removeValue(forKey: spec.name)
            } else if callArgumentTypeMismatch(expr: expr, param: spec) {
                if spec.typeText.contains("Bool"),
                   let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
                   boolGuardNames.contains(id) || boolBindingMap[spec.name] != nil
                {
                    continue
                }
                bindings.removeValue(forKey: spec.name)
            } else if spec.typeText.contains("Int"),
                      expr.as(DeclReferenceExprSyntax.self) != nil,
                      !expressionMatchesParamType(expr, param: spec)
            {
                bindings.removeValue(forKey: spec.name)
            }
        }
        for spec in plan.params where !spec.isClosure {
            guard let expr = bindings[spec.name],
                  let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
                  id != spec.name,
                  plan.params.contains(where: { $0.name == id && $0.name != spec.name })
            else { continue }
            if spec.typeText.contains("CGFloat") || spec.typeText.contains("UInt") || spec.typeText.contains("Int"),
               plan.params.contains(where: { $0.name == id && isPlainStringType($0.typeText) || $0.typeText.contains("String") })
            {
                bindings.removeValue(forKey: spec.name)
            }
        }
        var unlabeledQueue: [ExprSyntax] = node.arguments.compactMap { argument in
            if let label = argument.label?.text, label != "_" { return nil }
            return unwrapInOut(ExprSyntax(argument.expression))
        }
        var explicitArgs: [LabeledExprSyntax] = []
        var trailingClosure = node.trailingClosure
        let primaryClosureParam = plan.params.filter { isClosureLikeParam($0) }.last

        for spec in plan.params {
            if spec.isInout {
                let inner: ExprSyntax
                if let bound = bindings[spec.name] {
                    inner = bound
                } else if let recovered = recoverLocalDeclReference(from: node, names: [spec.name]) {
                    inner = recovered
                } else {
                    inner = KoParamSyntaxFactory.referenceExpr(spec.name)
                }
                explicitArgs.append(
                    KoParamSyntaxFactory.makeCallArgument(
                        for: spec,
                        expression: KoParamSyntaxFactory.inoutExpression(inner)
                    )
                )
                continue
            }
            if isClosureLikeParam(spec) {
                if primaryClosureParam?.name == spec.name, let closure = findClosureExpression(in: node) {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: normalizeClosureArgument(closure, for: spec)
                        )
                    )
                    trailingClosure = nil
                } else if let trailing = trailingClosure {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: normalizeClosureArgument(ExprSyntax(trailing), for: spec)
                        )
                    )
                    trailingClosure = nil
                } else if let bound = bindings[spec.name] {
                    let expr: ExprSyntax
                    if callArgumentTypeMismatch(expr: bound, param: spec, call: node) {
                        if let closure = findClosureExpression(in: node) {
                            expr = normalizeClosureArgument(closure, for: spec)
                        } else if spec.typeText.contains("inout") {
                            expr = KoParamSyntaxFactory.parseExpr("{ m in }")
                        } else {
                            expr = closureForwardExpression(for: spec, plan: plan, bindings: bindings)
                        }
                    } else {
                        expr = normalizeClosureArgument(bound, for: spec)
                    }
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr)
                    )
                } else if !unlabeledQueue.isEmpty, unlabeledQueue[0].as(ClosureExprSyntax.self) != nil {
                    let closure = unlabeledQueue.removeFirst()
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: normalizeClosureArgument(closure, for: spec)
                        )
                    )
                } else if spec.isClosure, trailingClosure == nil {
                    let expr: ExprSyntax
                    if callHadNilClosureArgument(node, for: spec)
                        || (isOptionalClosureParam(spec) && findClosureExpression(in: node) == nil)
                    {
                        expr = KoParamSyntaxFactory.parseExpr("nil")
                    } else {
                        expr = closureForwardExpression(for: spec, plan: plan, bindings: bindings)
                    }
                    explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                }
                continue
            }
            let expr: ExprSyntax
            if expectsDictionaryType(spec),
               (bindings[spec.name] == nil || bindings[spec.name]?.as(StringLiteralExprSyntax.self) != nil),
               let inferred = inferDictionaryArgument(from: node)
            {
                expr = inferred
            } else if let bound = bindings[spec.name] {
                if spec.typeText.contains("Bool"),
                   !(
                       callHasAuthoritativeLabeledBinding(
                           bound: bound,
                           for: spec,
                           in: node,
                           labelRemap: labelRemap
                       ) && !isLikelyNonBoolVariableReference(bound, in: node)
                   ),
                   (isSyntheticBoolLiteral(bound)
                       || (bound.as(DeclReferenceExprSyntax.self) != nil
                           && !expressionMatchesParamType(bound, param: spec))),
                   let recovered = recoverEnclosingFunctionParameter(for: spec, from: node)
                       ?? recoverBoolBindingExpression(
                           for: spec,
                           from: node,
                           usedBindings: &usedBindings,
                           originalParams: plan.originalParams,
                           boolMap: boolBindingMap
                       )
                       ?? boolBindingMap[spec.name]
                {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(for: spec, expression: recovered)
                    )
                    continue
                }
                if callArgumentTypeMismatch(expr: bound, param: spec, call: node),
                   let fill = missingArgExpression(for: spec, plan: plan)
                {
                    explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: fill))
                    continue
                }
                if !expectsDictionaryType(spec), expressionLooksDictionaryLike(bound, containing: Syntax(node)) {
                    if let fill = missingArgExpression(for: spec, plan: plan) {
                        expr = fill
                    } else {
                        continue
                    }
                } else if expectsDictionaryType(spec), !expressionLooksDictionaryLike(bound, containing: Syntax(node)) {
                    if let inferred = inferDictionaryArgument(from: node) {
                        expr = inferred
                    } else if let fill = missingArgExpression(for: spec, plan: plan) {
                        expr = fill
                    } else {
                        continue
                    }
                } else if isNilLiteral(bound), let recovered = recoverExpression(for: spec, from: node) {
                    expr = recovered
                } else if bound.as(ClosureExprSyntax.self) != nil, !isClosureLikeParam(spec) {
                    if let recovered = recoverExpression(for: spec, from: node) {
                        expr = recovered
                    } else if let fill = missingArgExpression(for: spec, plan: plan) {
                        expr = fill
                    } else {
                        continue
                    }
                } else if bound.as(StringLiteralExprSyntax.self) != nil, !isPlainStringType(spec.typeText),
                          let fill = missingArgExpression(for: spec, plan: plan)
                {
                    expr = fill
                } else if spec.typeText.contains("UIViewController"), isWrongViewControllerBinding(bound, for: spec) {
                    let vcCandidate: ExprSyntax? = {
                        if let candidate = bindings["vc"], !isWrongViewControllerBinding(candidate, for: spec) {
                            return candidate
                        }
                        return recoverLocalDeclReference(from: node, names: ["vc", "viewController"])
                            ?? recoverEnclosingFunctionParameter(for: spec, from: node)
                    }()
                    if let vcExpr = vcCandidate {
                        expr = vcExpr
                    } else if let fill = missingArgExpression(for: spec, plan: plan) {
                        expr = fill
                    } else {
                        continue
                    }
                } else if isAugmentPlaceholderLiteral(bound, for: spec),
                          let recovered = recoverWebEvalAnimationExpression(from: node)
                {
                    expr = recovered
                } else if shouldDiscardPlaceholderBinding(bound, for: spec, containing: Syntax(node)),
                          let recovered = recoverDataExpression(for: spec, from: node)
                              ?? recoverExpression(for: spec, from: node)
                {
                    expr = recovered
                } else if shouldDiscardPlaceholderBinding(bound, for: spec, containing: Syntax(node)), !unlabeledQueue.isEmpty {
                    expr = unlabeledQueue.removeFirst()
                } else {
                    expr = bound
                }
            } else if let recovered = recoverExpression(for: spec, from: node) {
                expr = recovered
            } else if let enclosing = recoverEnclosingFunctionParameter(for: spec, from: node) {
                expr = enclosing
            } else if !unlabeledQueue.isEmpty, spec.label == "_" || spec.label == spec.name {
                let next = unlabeledQueue[0]
                if next.as(ClosureExprSyntax.self) != nil, !isClosureLikeParam(spec) {
                    if let fill = missingArgExpression(for: spec, plan: plan) {
                        expr = fill
                    } else {
                        continue
                    }
                } else if callArgumentTypeMismatch(expr: next, param: spec),
                          let recovered = recoverEnclosingFunctionParameter(for: spec, from: node)
                              ?? recoverExpression(for: spec, from: node)
                {
                    expr = recovered
                    _ = unlabeledQueue.removeFirst()
                } else {
                    expr = unlabeledQueue.removeFirst()
                }
            } else if !unlabeledQueue.isEmpty,
                      unlabeledQueue.count == 1,
                      plan.params.filter({ !$0.isClosure }).allSatisfy({ bindings[$0.name] == nil })
            {
                expr = unlabeledQueue.removeFirst()
            } else if let enclosing = recoverEnclosingFunctionParameter(for: spec, from: node) {
                expr = enclosing
            } else if let resolved = resolveMissingOrRecoveredExpression(
                for: spec,
                from: node,
                plan: plan,
                labelRemap: labelRemap,
                usedBindings: &usedBindings
            ) {
                expr = resolved
            } else if !unlabeledQueue.isEmpty {
                expr = unlabeledQueue.removeFirst()
            } else {
                continue
            }
            explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
        }

        let regularPlan = plan.params.filter { !$0.isClosure }
        let unlabeledParamCount = regularPlan.filter { $0.label == "_" || $0.isUnlabeled }.count
        var unlabeledKept = 0
        var seenLabels = Set<String>()
        explicitArgs = explicitArgs.filter { arg in
            if let label = arg.label?.text, label != "_" {
                guard plan.params.contains(where: { matchesCallLabel(label, param: $0, labelRemap: labelRemap) }) else {
                    return false
                }
                return seenLabels.insert(label).inserted
            }
            guard unlabeledParamCount > 0 else { return false }
            unlabeledKept += 1
            return unlabeledKept <= unlabeledParamCount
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
        result = result.with(\.trailingClosure, trailingClosure)
        if node.trailingClosure != nil,
           result.trailingClosure == nil,
           !result.arguments.contains(where: { $0.expression.as(ClosureExprSyntax.self) != nil })
        {
            result = result.with(\.trailingClosure, node.trailingClosure)
        }
        if plan.mode == .syncSignature {
            let regular = plan.params.filter { !$0.isClosure }
            let filled = result.arguments.count + (result.trailingClosure != nil ? 1 : 0)
            if filled < regular.count {
                result = appendMissingCallArgs(result, plan: plan)
            }
        }
        return result
    }

    private static func appendCallArgumentIfNeeded(
        _ spec: KoParamSpec,
        expression: ExprSyntax,
        to explicitArgs: inout [LabeledExprSyntax]
    ) {
        if spec.label != "_",
           explicitArgs.contains(where: { $0.label?.text == spec.label })
        {
            return
        }
        explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expression))
    }

    /// rename/shuffle/augment 同步：只按当前外部 label 精确匹配，不走 legacy `on`→`service` 等启发式。
    private static func matchesCallLabelStrict(_ label: String, param: KoParamSpec) -> Bool {
        let label = normalizeExternalLabel(label)
        let paramLabel = normalizeExternalLabel(param.label)
        if paramLabel == label { return true }
        if paramLabel == "_" && param.name == label { return true }
        return false
    }

    /// rename / shuffle 同步：委托 `KoParamOriginalCallBinder`（与 augment sync 同一绑定器）。
    static func renameBindingsPreservingCallOrder(
        from call: FunctionCallExprSyntax,
        sourceParams: [KoParamSpec],
        plan: KoParamTransformPlan? = nil,
        labelRemap: [String: String] = [:]
    ) -> [String: ExprSyntax] {
        KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: sourceParams,
            plan: plan,
            labelRemap: labelRemap
        )
    }

    /// 增参前 label、增参后 label、以及 `labelRemap` 双向匹配（避免 partial sync 后只剩新 label 的调用绑不上）。
    static func matchesRenameCallLabel(
        _ label: String,
        originalParam param: KoParamSpec,
        plan: KoParamTransformPlan?,
        labelRemap: [String: String]
    ) -> Bool {
        let normalized = normalizeExternalLabel(label)
        if matchesCallLabelStrict(normalized, param: param) || normalized == param.name {
            return true
        }
        guard let plan else { return false }
        guard let current = plan.params.first(where: { $0.name == param.name && !$0.isSynthetic }) else {
            return false
        }
        let currentLabel = normalizeExternalLabel(current.label)
        if currentLabel == normalized { return true }
        if current.label == "_" && current.name == normalized { return true }
        for (oldLabel, newLabel) in labelRemap {
            let oldNorm = normalizeExternalLabel(oldLabel)
            let newNorm = normalizeExternalLabel(newLabel)
            if oldNorm == normalized {
                if oldLabel == param.label || param.name == oldLabel {
                    return true
                }
                if param.label == "_", param.name == oldLabel || param.name == oldNorm {
                    return true
                }
            }
            if newNorm == normalized {
                if newLabel == current.label || newLabel == current.name {
                    return true
                }
                if current.label == "_", current.name == newNorm {
                    return true
                }
            }
        }
        return false
    }

    /// rename 专用：只改写调用里实际出现的实参 label，未传参的形参依赖声明默认值。
    private static func rebuildRenameOnlyCall(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        bindings: [String: ExprSyntax]
    ) -> FunctionCallExprSyntax {
        var explicitArgs: [LabeledExprSyntax] = []
        var trailingClosure = node.trailingClosure
        for spec in plan.params {
            if isClosureLikeParam(spec) {
                if let closure = bindings[spec.name]?.as(ClosureExprSyntax.self) ?? node.trailingClosure {
                    trailingClosure = closure
                } else if let expr = bindings[spec.name] {
                    explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                }
                continue
            }
            guard let expr = bindings[spec.name] else { continue }
            explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
        }
        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        var result = node.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if result.leftParen == nil, !explicitArgs.isEmpty {
            result = result.with(\.leftParen, .leftParenToken())
            result = result.with(\.rightParen, .rightParenToken())
        }
        return result.with(\.trailingClosure, trailingClosure)
    }

    /// shuffle 专用：按 label/name 绑定原实参，按新声明顺序输出（label 不变）。
    private static func rebuildShuffleOnlyCall(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        let bindings = renameBindingsPreservingCallOrder(
            from: node,
            sourceParams: plan.originalParams,
            plan: plan,
            labelRemap: deriveLabelRemap(originalParams: plan.originalParams, currentParams: plan.params)
        )
        return rebuildRenameOnlyCall(node, plan: plan, bindings: bindings)
    }

    /// augment 专用：保留原有实参绑定，仅为 synthetic 补字面量。
    private static func rebuildAugmentOnlyCall(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        let labelRemap = deriveLabelRemap(originalParams: plan.originalParams, currentParams: plan.params)
        let originalBindings = renameBindingsPreservingCallOrder(
            from: node,
            sourceParams: plan.originalParams,
            plan: plan,
            labelRemap: labelRemap
        )
        var explicitArgs: [LabeledExprSyntax] = []
        var trailingClosure = node.trailingClosure
        for spec in plan.params {
            if isClosureLikeParam(spec) {
                if let closure = originalBindings[spec.name]?.as(ClosureExprSyntax.self) ?? node.trailingClosure {
                    trailingClosure = closure
                } else if let expr = originalBindings[spec.name] {
                    explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                } else if spec.isSynthetic, let fill = missingArgExpression(for: spec, plan: plan) {
                    explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: fill))
                }
                continue
            }
            if let expr = originalBindings[spec.name] {
                explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
            } else if spec.isSynthetic, let fill = missingArgExpression(for: spec, plan: plan) {
                explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: fill))
            }
        }
        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        var result = node.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if result.leftParen == nil, !explicitArgs.isEmpty {
            result = result.with(\.leftParen, .leftParenToken())
            result = result.with(\.rightParen, .rightParenToken())
        }
        return result.with(\.trailingClosure, trailingClosure)
    }

    /// 调用仍用增参前的内部名作 label（`isAuto:`→`thread:`），按形参名重绑并换成当前外部 label。
    private static func rebuildLegacyLabelCall(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        let labelRemap = deriveLabelRemap(originalParams: plan.originalParams, currentParams: plan.params)
        let originalBindings = renameBindingsPreservingCallOrder(
            from: node,
            sourceParams: plan.originalParams,
            plan: plan,
            labelRemap: labelRemap
        )
        if isRenameOnlyPlan(plan) {
            return rebuildRenameOnlyCall(node, plan: plan, bindings: originalBindings)
        }
        if shouldPreserveBindingsForAugment(node, plan: plan) {
            return rebuildAugmentOnlyCall(node, plan: plan)
        }
        let regularOrig = plan.originalParams.filter { !$0.isClosure }
        let regularNew = plan.params.filter { !$0.isClosure }
        if regularOrig.count == regularNew.count,
           regularOrig.allSatisfy({ originalBindings[$0.name] != nil })
        {
            var explicitArgs: [LabeledExprSyntax] = []
            var trailingClosure = node.trailingClosure
            for spec in plan.params {
                if isClosureLikeParam(spec) {
                    if let closure = originalBindings[spec.name]?.as(ClosureExprSyntax.self) ?? node.trailingClosure {
                        trailingClosure = closure
                    } else if let expr = originalBindings[spec.name] {
                        explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                    }
                    continue
                }
                guard let expr = originalBindings[spec.name] else { continue }
                explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
            }
            if explicitArgs.count > 1 {
                for index in 0..<(explicitArgs.count - 1) {
                    explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
                }
            }
            var result = node.with(\.arguments, LabeledExprListSyntax(explicitArgs))
            if result.leftParen == nil, !explicitArgs.isEmpty {
                result = result.with(\.leftParen, .leftParenToken())
                result = result.with(\.rightParen, .rightParenToken())
            }
            return result.with(\.trailingClosure, trailingClosure)
        }

        var usedBindings = Set<String>()
        _ = recoverBoolBindingMap(from: node, plan: plan)
        let bindings = KoParamCallMatcher.bindings(
            from: node,
            declarationParams: plan.params,
            trailingClosure: node.trailingClosure
        )
        var explicitArgs: [LabeledExprSyntax] = []
        var trailingClosure = node.trailingClosure
        for spec in plan.params {
            if isClosureLikeParam(spec) {
                if let closure = originalBindings[spec.name]?.as(ClosureExprSyntax.self)
                    ?? bindings[spec.name]?.as(ClosureExprSyntax.self)
                    ?? node.trailingClosure
                {
                    trailingClosure = closure
                } else if let expr = originalBindings[spec.name] ?? bindings[spec.name] {
                    explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                }
                continue
            }
            let expr: ExprSyntax
            if let bound = originalBindings[spec.name],
               !callArgumentTypeMismatch(expr: bound, param: spec)
            {
                expr = bound
            } else if let bound = bindings[spec.name] {
                if callArgumentTypeMismatch(expr: bound, param: spec),
                   let fill = missingArgExpression(for: spec, plan: plan)
                {
                    expr = fill
                } else {
                    expr = bound
                }
            } else if let legacy = node.arguments.first(where: { arg in
                guard let label = arg.label?.text else { return false }
                if label == spec.name && spec.label != label { return true }
                if matchesCallLabel(label, param: spec, labelRemap: labelRemap), label != spec.label { return true }
                return false
            }) {
                let raw = ExprSyntax(legacy.expression)
                if isSyntheticBoolLiteral(raw), spec.typeText.contains("Bool"),
                   let recovered = recoverBoolBindingExpression(
                       for: spec,
                       from: node,
                       usedBindings: &usedBindings,
                       originalParams: plan.originalParams
                   )
                {
                    expr = recovered
                } else {
                    expr = raw
                }
            } else if let resolved = resolveMissingOrRecoveredExpression(
                for: spec,
                from: node,
                plan: plan,
                labelRemap: labelRemap,
                usedBindings: &usedBindings
            ) {
                expr = resolved
            } else if let fill = missingArgExpression(for: spec, plan: plan) {
                expr = fill
            } else {
                continue
            }
            explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
        }
        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        var result = node.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if result.leftParen == nil, !explicitArgs.isEmpty {
            result = result.with(\.leftParen, .leftParenToken())
            result = result.with(\.rightParen, .rightParenToken())
        }
        return result.with(\.trailingClosure, trailingClosure)
    }

    /// 单/多个无 label 实参对应多个带外部 label 的形参（如 `ko_f(attribution)` → `row:…, rect: attribution, memory:…`）。
    private static func rebuildCallWithMandatoryLabels(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan,
        unlabeledExprs: [ExprSyntax]
    ) -> FunctionCallExprSyntax {
        let regular = plan.params.filter { !$0.isClosure }
        let origRegular = plan.originalParams.filter { !$0.isClosure }
        var queue = unlabeledExprs
        var explicitArgs: [LabeledExprSyntax] = []
        for (specIndex, spec) in regular.enumerated() {
            let expr: ExprSyntax
            if let nameIndex = queue.firstIndex(where: {
                ($0.as(DeclReferenceExprSyntax.self)?.baseName.text) == spec.name
            }) {
                expr = queue.remove(at: nameIndex)
            } else if let matchIndex = queue.firstIndex(where: { expressionMatchesParamType($0, param: spec) }) {
                expr = queue.remove(at: matchIndex)
            } else if spec.isUnlabeled, !queue.isEmpty {
                expr = queue.removeFirst()
            } else if !queue.isEmpty,
                      specIndex < origRegular.count,
                      origRegular[specIndex].name == spec.name,
                      origRegular[specIndex].label == "_" || origRegular[specIndex].isUnlabeled
            {
                // rename：`_ headers` → `server headers:` 时 `working` 等字典变量名不在启发式名单里。
                expr = queue.removeFirst()
            } else if let recovered = recoverExpression(for: spec, from: node) {
                expr = recovered
            } else if let fill = missingArgExpression(for: spec, plan: plan) {
                expr = fill
            } else {
                let literal = KoParamLiteralDefaults.literalOrZero(forTypeText: spec.typeText)
                expr = KoParamSyntaxFactory.parseExpr(literal)
            }
            explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
        }
        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        var result = node.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if result.leftParen == nil, !explicitArgs.isEmpty {
            result = result.with(\.leftParen, .leftParenToken())
            result = result.with(\.rightParen, .rightParenToken())
        }
        return result.with(\.trailingClosure, node.trailingClosure)
    }

    /// 参数包装为 `[String: Any]` 后，旧调用 `f(amount: x, currency: y)` 收成单字典实参。
    private static func rebuildDictionaryBundleCall(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax? {
        // 如 `ko_createOrder(data:, completion:)`：不能把 data+completion 收成单字典实参。
        guard plan.params.filter({ isClosureLikeParam($0) }).isEmpty else { return nil }
        let regular = plan.params.filter { !$0.isClosure }
        guard regular.count == 1, let bundle = regular.first, expectsDictionaryType(bundle) else { return nil }
        let labeled = node.arguments.filter { arg in
            guard let label = arg.label?.text, label != "_" else { return false }
            return true
        }
        guard labeled.count >= 2 else { return nil }
        var sourceSpecs: [KoParamSpec] = []
        var bindings: [String: ExprSyntax] = [:]
        for argument in labeled {
            guard let label = argument.label?.text else { continue }
            let expr = ExprSyntax(argument.expression)
            if callArgumentTypeMismatch(expr: expr, param: bundle) { continue }
            let name = label
            sourceSpecs.append(
                KoParamSpec(
                    label: label,
                    name: name,
                    typeText: "Any",
                    defaultValue: nil,
                    isSynthetic: false,
                    isClosure: false,
                    isInout: false,
                    useStatements: []
                )
            )
            bindings[name] = expr
        }
        guard sourceSpecs.count >= 2,
              let dictExpr = KoParamWrapPlanner.wrapCallExpression(
                  bindings: bindings,
                  sourceParams: sourceSpecs,
                  kind: .dictionary
              )
        else { return nil }
        let arg = KoParamSyntaxFactory.makeCallArgument(for: bundle, expression: dictExpr)
        var result = node.with(\.arguments, LabeledExprListSyntax([arg]))
        if result.leftParen == nil {
            result = result.with(\.leftParen, .leftParenToken()).with(\.rightParen, .rightParenToken())
        }
        return result.with(\.trailingClosure, nil)
    }

    /// 重绑：成员访问 → 形参名、字符串表达式 → String 形参、无 label 按序填充，最后按 label 匹配。
    private static func rebuildBindings(
        from node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> [String: ExprSyntax] {
        let labelRemap = deriveLabelRemap(originalParams: plan.originalParams, currentParams: plan.params)
        var result: [String: ExprSyntax] = [:]
        var used = Set<String>()

        for argument in node.arguments {
            let expr = ExprSyntax(argument.expression)
            if let member = expr.as(MemberAccessExprSyntax.self) {
                let prop = member.declName.baseName.text
                if let target = plan.params.first(where: { $0.name == prop && !used.contains($0.name) }) {
                    result[target.name] = expr
                    used.insert(target.name)
                }
            }
        }

        for argument in node.arguments {
            let expr = ExprSyntax(argument.expression)
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               let target = plan.params.first(where: {
                   !used.contains($0.name) && matchesDictionaryArgumentName(id, param: $0)
               })
            {
                result[target.name] = expr
                used.insert(target.name)
            } else if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               let target = plan.params.first(where: {
                   !used.contains($0.name) && matchesDataArgumentName(id, param: $0)
               })
            {
                result[target.name] = expr
                used.insert(target.name)
            } else if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
                      let target = plan.params.first(where: {
                          $0.name == id && !used.contains($0.name) && (isArrayParam($0) || isPlainStringParam($0))
                      })
            {
                result[target.name] = expr
                used.insert(target.name)
            }
        }

        for argument in node.arguments {
            let expr = ExprSyntax(argument.expression)
            guard exprLooksStringLike(expr) else { continue }
            if result.values.contains(where: { $0.description == expr.description }) { continue }
            if let target = plan.params.first(where: {
                !used.contains($0.name) && !$0.isClosure && isPlainStringParam($0)
            }) {
                result[target.name] = expr
                used.insert(target.name)
            }
        }

        let unlabeledExprs: [ExprSyntax] = node.arguments.compactMap { argument in
            if let label = argument.label?.text, label != "_" { return nil }
            return ExprSyntax(argument.expression)
        }
        let regularParams = plan.params.filter { !$0.isClosure }
        let allUnlabeledMatchParamNames = unlabeledExprs.count >= 2
            && unlabeledExprs.allSatisfy { expr in
                guard let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text else { return false }
                return regularParams.contains { $0.name == id }
            }
        if !allUnlabeledMatchParamNames,
           unlabeledExprs.count == regularParams.count,
           unlabeledExprs.count >= 2,
           unlabeledExprs.count <= 4
        {
            let forwards = KoTupleMemberForwardTable.forwardMap(before: node)
            for (expr, param) in zip(unlabeledExprs, regularParams) where !used.contains(param.name) {
                let bindingExpr = KoTupleMemberForwardTable.bindingExpression(for: expr, forwards: forwards)
                if KoTupleMemberForwardTable.hasTupleForward(for: expr, forwards: forwards)
                    || KoParamCallArgumentBuilder.acceptsPositionalCallExpression(
                        bindingExpr,
                        for: param,
                        tupleForwards: forwards
                    )
                {
                    result[param.name] = expr
                    used.insert(param.name)
                }
            }
        }
        var paramIndex = 0
        let positionalUnlabeled = unlabeledExprs.count >= 2
        if positionalUnlabeled {
            var pending = unlabeledExprs
            for expr in pending where expr.as(StringLiteralExprSyntax.self) != nil {
                if let target = plan.params.first(where: {
                    !used.contains($0.name) && !$0.isClosure && $0.typeText.contains("String")
                }) {
                    result[target.name] = expr
                    used.insert(target.name)
                }
            }
            pending = pending.filter { expr in !result.values.contains { $0.description == expr.description } }
            for expr in pending {
                if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
                   let target = plan.params.first(where: {
                       !used.contains($0.name) && !$0.isClosure
                           && ($0.name == id || $0.typeText.contains("UIViewController"))
                   })
                {
                    result[target.name] = expr
                    used.insert(target.name)
                }
            }
        }
        if !positionalUnlabeled, unlabeledExprs.count == 1, let expr = unlabeledExprs.first {
            let open = plan.params.filter { !$0.isClosure && !used.contains($0.name) }
            if isSubscriptLike(expr),
               let target = open.first(where: {
                   $0.label == "index"
                       || $0.name == "string"
                       || $0.name.replacingOccurrences(of: "`", with: "") == "string"
                       || $0.typeText.contains("String?")
               })
            {
                result[target.name] = expr
                used.insert(target.name)
            } else if open.count == 1 {
                result[open[0].name] = expr
                used.insert(open[0].name)
            } else if let txn = open.first(where: { $0.typeText.contains("PaymentTransaction") }) {
                result[txn.name] = expr
                used.insert(txn.name)
            } else if let cfg = open.first(where: { $0.typeText.contains("WKWebViewConfiguration") }),
                      expr.as(DeclReferenceExprSyntax.self)?.baseName.text == "config"
            {
                result[cfg.name] = expr
                used.insert(cfg.name)
            } else if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
                      let target = open.first(where: { $0.name == id })
            {
                result[target.name] = expr
                used.insert(target.name)
            }
        }
        for expr in unlabeledExprs {
            if result.values.contains(where: { $0.description == expr.description }) { continue }
            if !positionalUnlabeled,
               let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               let target = plan.params.first(where: { $0.name == id && !used.contains($0.name) })
            {
                result[target.name] = expr
                used.insert(target.name)
                continue
            }
            while paramIndex < plan.params.count {
                let param = plan.params[paramIndex]
                paramIndex += 1
                if used.contains(param.name) || param.isTrailingClosureParam { continue }
                if !positionalUnlabeled, param.label != "_", param.label != param.name { continue }
                result[param.name] = expr
                used.insert(param.name)
                break
            }
        }
        if positionalUnlabeled {
            paramIndex = 0
            for expr in unlabeledExprs where !result.values.contains(where: { $0.description == expr.description }) {
                while paramIndex < plan.params.count {
                    let param = plan.params[paramIndex]
                    paramIndex += 1
                    if used.contains(param.name) || param.isTrailingClosureParam { continue }
                    result[param.name] = expr
                    used.insert(param.name)
                    break
                }
            }
        }
        for argument in node.arguments {
            let expr = ExprSyntax(argument.expression)
            guard let label = argument.label?.text, label != "_" else { continue }
            if result.values.contains(where: { $0.description == expr.description }) { continue }
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               let target = plan.params.first(where: { $0.name == id && !used.contains($0.name) })
            {
                result[target.name] = expr
                used.insert(target.name)
                continue
            }
            if let param = plan.params.first(where: {
                !used.contains($0.name) && matchesCallLabel(label, param: $0, labelRemap: labelRemap)
            }) {
                if param.typeText.contains("Any") || param.name == "body",
                   expr.as(DeclReferenceExprSyntax.self)?.baseName.text == "vc",
                   result["body"] != nil || result["auth"] != nil
                {
                    continue
                }
                if param.typeText.contains("UIViewController"),
                   (expr.as(MemberAccessExprSyntax.self) != nil
                       || (expr.as(DeclReferenceExprSyntax.self)?.baseName.text == "vc"
                           && plan.params.contains(where: { $0.name == "body" })))
                {
                    continue
                }
                if exprLooksStringLike(expr), !isPlainStringType(param.typeText) { continue }
                if expr.as(StringLiteralExprSyntax.self) != nil, expectsDictionaryType(param) { continue }
                if expectsDictionaryType(param), expressionSuppliesDictionaryValue(expr) {
                    result[param.name] = expr
                    used.insert(param.name)
                    continue
                }
                if expectsDictionaryType(param),
                   expr.as(DeclReferenceExprSyntax.self) != nil,
                   !expressionLooksDictionaryLike(expr)
                {
                    continue
                }
                if callArgumentTypeMismatch(expr: expr, param: param) { continue }
                if !isPlainStringParam(param),
                   let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
                   let stringTarget = plan.params.first(where: {
                       isPlainStringType($0.typeText)
                           && ($0.name == id || $0.name == "value" || $0.label == "footer")
                   })
                {
                    result[stringTarget.name] = expr
                    used.insert(stringTarget.name)
                    continue
                }
                result[param.name] = expr
                used.insert(param.name)
                continue
            }
            if let param = plan.params.first(where: { $0.name == label && !used.contains($0.name) }) {
                if param.typeText.contains("UIViewController"),
                   expr.as(MemberAccessExprSyntax.self) != nil,
                   let vcExpr = result["vc"]
                {
                    result[param.name] = vcExpr
                } else if callArgumentTypeMismatch(expr: expr, param: param) {
                    continue
                } else {
                    result[param.name] = expr
                }
                used.insert(param.name)
            }
        }
        if let trailing = node.trailingClosure {
            let trailingExpr = ExprSyntax(trailing)
            if let closureParam = plan.params.first(where: {
                isClosureLikeParam($0) && (result[$0.name] == nil || isNilLiteral(result[$0.name]!))
            }) {
                result[closureParam.name] = trailingExpr
                used.insert(closureParam.name)
            } else if let valueParam = plan.params.first(where: { $0.name == "value" }),
                      result[valueParam.name] == nil || isNilLiteral(result[valueParam.name]!)
            {
                result[valueParam.name] = trailingExpr
                used.insert(valueParam.name)
            }
        }
        return result
    }

    private static func closureForwardExpression(
        for spec: KoParamSpec,
        plan: KoParamTransformPlan,
        bindings: [String: ExprSyntax] = [:]
    ) -> ExprSyntax {
        let candidates = [spec.name, "block", "handler", "callback", "completion", spec.label]
        for name in candidates {
            if let expr = bindings[name] {
                return expr
            }
        }
        if KoStorageCallLiteralPolicy.isStorageValueParameter(
            methodName: plan.methodName,
            spec: spec,
            declarationParams: plan.params
        ) {
            return KoStorageCallLiteralPolicy.generatedExpression(for: spec)
        }
        if isOptionalClosureParam(spec) {
            return KoParamSyntaxFactory.parseExpr("nil")
        }
        if spec.isClosure || spec.typeText.contains("->") {
            if spec.typeText.contains("inout") {
                return KoParamSyntaxFactory.parseExpr("{ m in }")
            }
            if isZeroArgumentClosureType(spec.typeText) {
                return KoParamSyntaxFactory.parseExpr("{ }")
            }
            return KoParamSyntaxFactory.parseExpr("{ _ in }")
        }
        if spec.typeText.trimmingCharacters(in: .whitespacesAndNewlines).hasSuffix("?") {
            let text = KoParamLiteralDefaults.literalForCallFill(forTypeText: spec.typeText)
            return KoParamSyntaxFactory.parseExpr(text)
        }
        return KoParamSyntaxFactory.referenceExpr(spec.name)
    }

    /// 保留已有实参，仅追加声明中缺失的形参（默认值或 `completion` 等同名转发）。
    private static func appendMissingCallArgs(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> FunctionCallExprSyntax {
        var explicitArgs = Array(node.arguments)
        let trailingClosure = node.trailingClosure
        let bindings = KoParamCallMatcher.bindings(
            from: node,
            declarationParams: plan.params,
            trailingClosure: node.trailingClosure
        )
        let labelRemap = deriveLabelRemap(originalParams: plan.originalParams, currentParams: plan.params)
        var usedBindings = Set<String>()

        for spec in plan.params {
            if spec.isClosure {
                if node.trailingClosure != nil { continue }
                if bindings[spec.name] != nil { continue }
                let expr = closureForwardExpression(for: spec, plan: plan, bindings: bindings)
                explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
                continue
            }
            if callHasLabel(spec.label, orName: spec.name, in: node) { continue }
            if paramIsSatisfied(spec, in: node, bindings: bindings) { continue }
            guard let expr = resolveMissingOrRecoveredExpression(
                for: spec,
                from: node,
                plan: plan,
                labelRemap: labelRemap,
                usedBindings: &usedBindings
            ) else { continue }
            appendCallArgumentIfNeeded(spec, expression: expr, to: &explicitArgs)
        }

        explicitArgs = reorderCallArgumentsByPlan(explicitArgs, plan: plan)

        var seenLabels = Set<String>()
        explicitArgs = explicitArgs.filter { arg in
            guard let label = arg.label?.text, label != "_" else { return true }
            return seenLabels.insert(label).inserted
        }
        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }

        var result = node.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        if result.leftParen == nil, !explicitArgs.isEmpty {
            result = result.with(\.leftParen, .leftParenToken())
            result = result.with(\.rightParen, .rightParenToken())
        }
        result = result.with(\.trailingClosure, trailingClosure)
        return result
    }

    /// 按声明形参顺序排列调用实参（Swift 要求带 label 的实参遵循形参声明顺序）。
    private static func reorderCallArgumentsByPlan(
        _ args: [LabeledExprSyntax],
        plan: KoParamTransformPlan
    ) -> [LabeledExprSyntax] {
        var remaining = args
        var ordered: [LabeledExprSyntax] = []

        func takeArgument(for spec: KoParamSpec) -> LabeledExprSyntax? {
            if let index = remaining.firstIndex(where: { arg in
                if let label = arg.label?.text, label != "_" {
                    return matchesCallLabel(label, param: spec)
                }
                return spec.label == "_" || spec.isUnlabeled
            }) {
                return remaining.remove(at: index)
            }
            return nil
        }

        for spec in plan.params {
            if let arg = takeArgument(for: spec) {
                ordered.append(arg)
            }
        }
        if !remaining.isEmpty {
            ordered.append(contentsOf: remaining)
        }
        return ordered
    }

    /// 增参占位 `title: 0` 等不应占用引用/对象形参，优先消费无 label 实参队列。
    private static func recoverDataExpression(
        for spec: KoParamSpec,
        from node: FunctionCallExprSyntax
    ) -> ExprSyntax? {
        guard expectsDataType(spec) else { return nil }
        for argument in node.arguments {
            let expr = ExprSyntax(argument.expression)
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               dataArgumentNames.contains(id),
               !variableNameSuppliesDictionaryValue(id, containing: Syntax(node))
            {
                return expr
            }
        }
        return nil
    }

    private static func shouldDiscardPlaceholderBinding(
        _ expr: ExprSyntax,
        for spec: KoParamSpec,
        containing: Syntax? = nil
    ) -> Bool {
        if expr.as(StringLiteralExprSyntax.self) != nil, !isPlainStringType(spec.typeText) {
            return true
        }
        if expectsDataType(spec) {
            return expr.as(IntegerLiteralExprSyntax.self) != nil
                || expr.as(FloatLiteralExprSyntax.self) != nil
        }
        if expectsDictionaryType(spec) {
            if expr.as(StringLiteralExprSyntax.self) != nil { return true }
            if expr.as(IntegerLiteralExprSyntax.self) != nil { return true }
            return !expressionLooksDictionaryLike(expr, containing: containing)
        }
        guard expr.as(IntegerLiteralExprSyntax.self) != nil else { return false }
        let t = spec.typeText
        if t.contains("Int") || t.contains("UInt") || t.contains("Bool") { return false }
        if t.contains("CGFloat") || t.contains("Double") || t.contains("Float") { return false }
        return true
    }

    private static func callHasLabel(_ label: String, orName name: String, in call: FunctionCallExprSyntax) -> Bool {
        for argument in call.arguments {
            guard let argLabel = argument.label?.text, argLabel != "_" else { continue }
            if argLabel == label { return true }
            if label == "_" && argLabel == name { return true }
            if label == name && argLabel == name { return true }
        }
        return false
    }
}
