import Foundation
import SwiftSyntax

/// 规划期记录的显式实参映射；调用点 sync 按表执行，不做 `patchDictionaryBindingMismatches` 推测。
struct KoParamArgumentMapping: Equatable {
    enum Kind: Equatable {
        case augment
        case rename
        case shuffle
        case wrap(KoParamWrapKind)
        /// func-wrapper：`ko_x` → `ko_xNew`，原实参 forward + synthetic 字面量。
        case newWrapper
        /// regroup / sync-calls：从 `originalParams` → 当前声明补齐调用点。
        case syncSignature
    }

    enum Action: Equatable {
        /// 保留增参前该形参在调用点的实参表达式。
        /// `optionalAtCallSite`：规划期根据声明默认值记录；为 true 时调用未传则省略实参。
        case forward(originalName: String, optionalAtCallSite: Bool)
        /// synthetic 形参在调用点填入的字面量。
        case syntheticLiteral(String)
        /// wrap：将多个源形参聚合成 bundle 实参。
        case bundle(sources: [String], kind: KoParamWrapKind)
    }

    let kind: Kind
    /// 新签名形参内部名 → 映射动作。
    let actions: [String: Action]
    /// 新签名形参输出顺序（含 closure）。
    let outputOrder: [String]
    /// 旧外部 label → 新外部 label（rename 专用）。
    let labelRemap: [String: String]

    // MARK: - Record at plan time

    /// func-wrapper：`ko_x` 调用改 `ko_xNew` 时按表补齐原实参 + synthetic 字面量。
    static func recordNewWrapper(route: KoRegroupMethodRoute) -> KoParamArgumentMapping? {
        guard route.wrapStyle == .newWrapper, !route.syntheticParams.isEmpty else { return nil }
        let publicParams = KoParamCallArgumentBuilder.mergedPublicParams(
            originalParams: route.originalParams,
            syntheticParams: route.syntheticParams
        )
        let syntheticNames = Set(route.syntheticParams.map(\.name))
        var actions: [String: Action] = [:]
        for spec in publicParams {
            if syntheticNames.contains(spec.name) {
                let literal = spec.defaultValue
                    ?? KoParamLiteralDefaults.literalForCallFill(forTypeText: spec.typeText)
                    ?? "0"
                actions[spec.name] = .syntheticLiteral(literal)
            } else {
                actions[spec.name] = recordForward(
                    originalName: spec.name,
                    currentSpec: spec,
                    originalParams: route.originalParams
                )
            }
        }
        return KoParamArgumentMapping(
            kind: .newWrapper,
            actions: actions,
            outputOrder: publicParams.map(\.name),
            labelRemap: [:]
        )
    }

    static func record(from plan: KoParamTransformPlan) -> KoParamArgumentMapping? {
        switch plan.mode {
        case .unchanged:
            return nil
        case .syncSignature:
            return recordSyncSignature(plan)
        case .wrap(let kind):
            return recordWrap(plan, kind: kind)
        case .augment:
            if KoParamCallArgumentBuilder.isShuffleOnlyPlan(plan) {
                return recordShuffle(plan)
            }
            if KoParamCallArgumentBuilder.isRenameOnlyPlan(plan) {
                return recordRename(plan)
            }
            return recordAugment(plan)
        }
    }

    private static func recordSyncSignature(_ plan: KoParamTransformPlan) -> KoParamArgumentMapping {
        let originalNames = Set(plan.originalParams.map(\.name))
        var actions: [String: Action] = [:]
        for spec in plan.params {
            if originalNames.contains(spec.name) {
                actions[spec.name] = recordForward(
                    originalName: spec.name,
                    currentSpec: spec,
                    originalParams: plan.originalParams
                )
            } else if spec.isClosure {
                actions[spec.name] = recordForward(
                    originalName: spec.name,
                    currentSpec: spec,
                    originalParams: plan.originalParams
                )
            } else {
                let literal = spec.defaultValue
                    ?? KoParamLiteralDefaults.literalForCallFill(forTypeText: spec.typeText)
                    ?? "0"
                actions[spec.name] = .syntheticLiteral(literal)
            }
        }
        return KoParamArgumentMapping(
            kind: .syncSignature,
            actions: actions,
            outputOrder: plan.params.map(\.name),
            labelRemap: KoParamCallArgumentBuilder.deriveLabelRemap(
                originalParams: plan.originalParams,
                currentParams: plan.params
            )
        )
    }

    private static func recordAugment(_ plan: KoParamTransformPlan) -> KoParamArgumentMapping {
        var actions: [String: Action] = [:]
        for spec in plan.params {
            if spec.isSynthetic {
                let literal = spec.defaultValue
                    ?? KoParamLiteralDefaults.literalForCallFill(forTypeText: spec.typeText)
                    ?? "0"
                actions[spec.name] = .syntheticLiteral(literal)
            } else {
                let originalName = plan.originalParams.first(where: {
                    $0.name == spec.name && !$0.isSynthetic
                })?.name ?? spec.name
                actions[spec.name] = recordForward(
                    originalName: originalName,
                    currentSpec: spec,
                    originalParams: plan.originalParams
                )
            }
        }
        return KoParamArgumentMapping(
            kind: .augment,
            actions: actions,
            outputOrder: plan.params.map(\.name),
            labelRemap: KoParamCallArgumentBuilder.deriveLabelRemap(
                originalParams: plan.originalParams,
                currentParams: plan.params
            )
        )
    }

    private static func recordRename(_ plan: KoParamTransformPlan) -> KoParamArgumentMapping {
        var actions: [String: Action] = [:]
        for spec in plan.params where !spec.isSynthetic {
            let originalName = plan.originalParams.first(where: {
                $0.name == spec.name && !$0.isSynthetic
            })?.name ?? spec.name
            actions[spec.name] = recordForward(
                originalName: originalName,
                currentSpec: spec,
                originalParams: plan.originalParams
            )
        }
        return KoParamArgumentMapping(
            kind: .rename,
            actions: actions,
            outputOrder: plan.params.map(\.name),
            labelRemap: KoParamCallArgumentBuilder.deriveLabelRemap(
                originalParams: plan.originalParams,
                currentParams: plan.params
            )
        )
    }

    private static func recordShuffle(_ plan: KoParamTransformPlan) -> KoParamArgumentMapping {
        var actions: [String: Action] = [:]
        for spec in plan.params {
            actions[spec.name] = recordForward(
                originalName: spec.name,
                currentSpec: spec,
                originalParams: plan.originalParams
            )
        }
        return KoParamArgumentMapping(
            kind: .shuffle,
            actions: actions,
            outputOrder: plan.params.map(\.name),
            labelRemap: [:]
        )
    }

    private static func recordWrap(_ plan: KoParamTransformPlan, kind: KoParamWrapKind) -> KoParamArgumentMapping? {
        let sources = plan.wrappedSourceParams.filter { !$0.isClosure }.map(\.name)
        guard !sources.isEmpty else { return nil }
        var actions: [String: Action] = [:]
        for spec in plan.params {
            if spec.isClosure {
                actions[spec.name] = recordForward(
                    originalName: spec.name,
                    currentSpec: spec,
                    originalParams: plan.wrappedSourceParams
                )
            } else {
                actions[spec.name] = .bundle(sources: sources, kind: kind)
            }
        }
        return KoParamArgumentMapping(
            kind: .wrap(kind),
            actions: actions,
            outputOrder: plan.params.map(\.name),
            labelRemap: [:]
        )
    }

    /// 规划期：形参在调用点是否可省略（依赖声明默认值，非推测）。
    static func isOptionalAtCallSite(
        originalName: String,
        currentSpec: KoParamSpec,
        originalParams: [KoParamSpec]
    ) -> Bool {
        if currentSpec.isSynthetic { return false }
        let source = originalParams.first(where: { $0.name == originalName }) ?? currentSpec
        if source.isClosure || KoParamCallArgumentBuilder.isClosureLikeParam(source) {
            if let defaultValue = source.defaultValue { return !defaultValue.isEmpty }
            return source.typeText.hasSuffix("?")
        }
        return source.defaultValue != nil
    }

    private static func recordForward(
        originalName: String,
        currentSpec: KoParamSpec,
        originalParams: [KoParamSpec]
    ) -> Action {
        .forward(
            originalName: originalName,
            optionalAtCallSite: isOptionalAtCallSite(
                originalName: originalName,
                currentSpec: currentSpec,
                originalParams: originalParams
            )
        )
    }
}

/// 调用点 sync 唯一绑定入口：按 **增参前** `originalParams` 的 label / 位序 / 变量名绑定。
enum KoParamOriginalCallBinder {
    static func bind(
        from call: FunctionCallExprSyntax,
        originalParams: [KoParamSpec],
        plan: KoParamTransformPlan? = nil,
        labelRemap: [String: String] = [:],
        tupleForwards: [String: ExprSyntax]? = nil
    ) -> [String: ExprSyntax] {
        let forwards = tupleForwards ?? KoTupleMemberForwardTable.forwardMap(before: call)
        var result: [String: ExprSyntax] = [:]
        var usedArgs = Set<Int>()
        let enumerated = Array(call.arguments.enumerated())
        let regular = originalParams.filter { !$0.isTrailingClosureParam }
        let closures = originalParams.filter(\.isTrailingClosureParam)

        // 1. 有 external label 的实参
        for (index, argument) in enumerated {
            guard let label = argument.label?.text, label != "_" else { continue }
            guard let param = KoParamCallArgumentBuilder.resolveLabeledParam(
                label: label,
                in: regular.filter { result[$0.name] == nil },
                expression: callExpression(argument.expression),
                plan: plan,
                labelRemap: labelRemap
            ) else { continue }
            usedArgs.insert(index)
            result[param.name] = callExpression(argument.expression)
        }

        if let (arrayName, subs) = KoParamCallArgumentBuilder.targetsSubscriptForwardingContext(
            from: call,
            originalParams: originalParams
        ) {
            let nameMap = KoParamCallArgumentBuilder.targetsArrayLiteralNameToIndex(
                from: call,
                arrayName: arrayName
            )
            for param in regular where result[param.name] == nil {
                let index = nameMap?[param.name]
                    ?? regular.firstIndex(where: { $0.name == param.name })
                guard let index else { continue }
                if let expr = subs[index] {
                    result[param.name] = expr
                    continue
                }
                if regular.count == 1, subs.count == 1, let only = subs.values.first {
                    result[param.name] = only
                    continue
                }
                if let expr = KoParamCallArgumentBuilder.synthesizedTargetsSubscriptCast(
                    arrayName: arrayName,
                    index: index,
                    param: param
                ) {
                    result[param.name] = expr
                }
            }
        } else {
            // 2. 无 label 实参按变量名匹配（须类型相容；数值形参不与同名变量强行绑定）
            for (index, argument) in enumerated {
                guard !usedArgs.contains(index) else { continue }
                guard argument.label == nil || argument.label?.text == "_" else { continue }
                let raw = callExpression(argument.expression)
                let bindingExpr = KoTupleMemberForwardTable.bindingExpression(for: raw, forwards: forwards)
                guard let id = KoParamCallArgumentBuilder.positionalBindingRootName(bindingExpr) else { continue }
                let expr = unwrapInOut(bindingExpr)
                guard let param = regular.first(where: {
                    $0.name == id
                        && result[$0.name] == nil
                        && acceptsNameBasedBinding(expr, for: $0)
                }) else { continue }
                usedArgs.insert(index)
                result[param.name] = callExpression(argument.expression)
            }

            // 3–4. 按 originalParams 位序消费剩余无 label 实参。
            var remainingUnlabeled = enumerated.compactMap { index, argument -> (Int, ExprSyntax)? in
                guard !usedArgs.contains(index) else { return nil }
                guard argument.label == nil || argument.label?.text == "_" else { return nil }
                return (index, callExpression(argument.expression))
            }
            var cursor = 0
            for param in regular where result[param.name] == nil {
                guard acceptsPositionalSlot(for: param, call: call, labelRemap: labelRemap) else { continue }
                guard cursor < remainingUnlabeled.count else { continue }
                let (index, expr) = remainingUnlabeled[cursor]
                guard !usedArgs.contains(index) else {
                    cursor += 1
                    continue
                }
                let bindingExpr = KoTupleMemberForwardTable.bindingExpression(for: expr, forwards: forwards)
                guard KoTupleMemberForwardTable.hasTupleForward(for: expr, forwards: forwards)
                    || KoParamCallArgumentBuilder.acceptsPositionalCallExpression(
                        bindingExpr,
                        for: param,
                        tupleForwards: forwards
                    )
                else { continue }
                cursor += 1
                usedArgs.insert(index)
                result[param.name] = expr
            }
        }

        for param in closures {
            if let match = enumerated.first(where: { index, argument in
                guard !usedArgs.contains(index) else { return false }
                guard let label = argument.label?.text, label != "_" else { return false }
                return matchesCallLabel(
                    label,
                    originalParam: param,
                    plan: plan,
                    labelRemap: labelRemap
                )
            }) {
                usedArgs.insert(match.offset)
                result[param.name] = callExpression(match.element.expression)
            }
        }

        if let trailing = call.trailingClosure {
            if let param = regular.first(where: { $0.isClosure && result[$0.name] == nil }) {
                result[param.name] = ExprSyntax(trailing)
            } else if let param = closures.first(where: { result[$0.name] == nil }) {
                result[param.name] = ExprSyntax(trailing)
            }
        }

        return result
    }

    /// 调用点未写出该形参的外部 label 时，仍可按声明位序用无 label 实参填充（兼容 `ko_webEval(vc, script)`）。
    private static func acceptsPositionalSlot(
        for param: KoParamSpec,
        call: FunctionCallExprSyntax,
        labelRemap: [String: String]
    ) -> Bool {
        if param.isUnlabeled { return true }
        return !callPresentsExternalLabel(for: param, call: call, labelRemap: labelRemap)
    }

    private static func callPresentsExternalLabel(
        for param: KoParamSpec,
        call: FunctionCallExprSyntax,
        labelRemap: [String: String]
    ) -> Bool {
        for argument in call.arguments {
            guard let label = argument.label?.text, label != "_" else { continue }
            if KoParamCallArgumentBuilder.matchesCallLabel(label, param: param, labelRemap: labelRemap) {
                return true
            }
        }
        return false
    }

    /// 变量名与形参内部名相同才尝试按名绑定；`progress: KoProgressView` 不得绑到 `CGFloat progress`。
    private static func acceptsNameBasedBinding(_ expr: ExprSyntax, for param: KoParamSpec) -> Bool {
        guard let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text, id == param.name else {
            return false
        }
        let type = param.typeText
        if type.contains("CGFloat") || type.contains("Double") || type.contains("Int") || type.contains("UInt") {
            return false
        }
        return KoParamCallArgumentBuilder.acceptsCallExpression(expr, for: param)
    }

    private static func matchesCallLabel(
        _ label: String,
        originalParam param: KoParamSpec,
        plan: KoParamTransformPlan?,
        labelRemap: [String: String]
    ) -> Bool {
        if let plan {
            return KoParamCallArgumentBuilder.matchesRenameCallLabel(
                label,
                originalParam: param,
                plan: plan,
                labelRemap: labelRemap
            )
        }
        return matchesOriginalLabel(label, param: param, labelRemap: labelRemap)
    }

    private static func matchesOriginalLabel(
        _ label: String,
        param: KoParamSpec,
        labelRemap: [String: String]
    ) -> Bool {
        let normalized = normalizeLabel(label)
        let paramLabel = normalizeLabel(param.label)
        if paramLabel == normalized { return true }
        if paramLabel == "_" && param.name == normalized { return true }
        if labelRemap[normalized] == param.label || labelRemap[normalized] == param.name {
            return true
        }
        return false
    }

    private static func normalizeLabel(_ label: String) -> String {
        label == "_" ? "" : label
    }

    private static func unwrapInOut(_ expr: ExprSyntax) -> ExprSyntax {
        if let inoutExpr = expr.as(InOutExprSyntax.self) {
            return ExprSyntax(inoutExpr.expression)
        }
        return expr
    }

    private static func callExpression(_ expression: ExprSyntax) -> ExprSyntax {
        if let inoutExpr = expression.as(InOutExprSyntax.self) {
            return ExprSyntax(inoutExpr.expression)
        }
        return expression
    }
}

enum KoParamStrictCallBinder {
    static func bind(
        from call: FunctionCallExprSyntax,
        originalParams: [KoParamSpec],
        labelRemap: [String: String] = [:]
    ) -> [String: ExprSyntax] {
        KoParamOriginalCallBinder.bind(
            from: call,
            originalParams: originalParams,
            plan: nil,
            labelRemap: labelRemap
        )
    }
}
