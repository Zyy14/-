import SwiftParser
import SwiftSyntax

final class KoParamTransformRewriter: KoSyntaxRewriterBase {
    private let catalog: KoCallSitePlanCatalog
    private let legacyPlans: [String: KoParamTransformPlan]
    /// 默认 false：调用点由 `ParamTransformPass` 末尾 `KoCallSiteSyncPass` 处理；true 时用 SyntaxRewriter 改调用点（易崩溃，仅调试）。
    private let rewriteCallSites: Bool

    init(sourceFile: KoSourceFile, catalog: KoCallSitePlanCatalog, rewriteCallSites: Bool = false) {
        self.catalog = catalog
        self.legacyPlans = [:]
        self.rewriteCallSites = rewriteCallSites
        super.init(sourceFile: sourceFile)
    }

    init(sourceFile: KoSourceFile, plans: [String: KoParamTransformPlan], rewriteCallSites: Bool = false) {
        self.catalog = KoCallSitePlanCatalog(byName: Dictionary(
            uniqueKeysWithValues: plans.map { ($0.key, [$0.value]) }
        ))
        self.legacyPlans = plans
        self.rewriteCallSites = rewriteCallSites
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
        let name = node.name.text
        let isStatic = node.modifiers.contains(where: { $0.name.text == "static" })
        let regularCount = node.signature.parameterClause.parameters.filter {
            !$0.type.trimmedDescription.contains("->")
        }.count
        let plan: KoParamTransformPlan
        if let declPlan = catalog.planForDeclaration(
            name: name,
            isStatic: isStatic,
            regularParamCount: regularCount
        ) {
            plan = declPlan
        } else if let legacy = legacyPlans[name] {
            plan = legacy
        } else {
            return DeclSyntax(super.visit(node))
        }
        if case .syncSignature = plan.mode {
            return DeclSyntax(super.visit(node))
        }

        let newParams = KoParamSyntaxFactory.makeParameterList(plan.params)
        var updated = node.with(
            \.signature,
            node.signature.with(
                \.parameterClause,
                node.signature.parameterClause.with(\.parameters, newParams)
            )
        )

        var prependLines: [String] = []
        switch plan.mode {
        case .wrap:
            prependLines = plan.unwrapStatements
        case .augment, .unchanged:
            prependLines = KoParamUseTemplateLoader.wrappedInsertLines(for: plan.params)
        case .syncSignature:
            prependLines = []
        }
        if !prependLines.isEmpty {
            let newBody = KoParamBodyInserter.prepend(
                prependLines,
                to: updated.body,
                returnType: updated.signature.returnClause?.type
            )
            updated = updated.with(\.body, newBody)
        }

        let needsImplForward: Bool = {
            if case .wrap = plan.mode { return true }
            return !plan.unwrapStatements.isEmpty
                || plan.params.count > plan.originalParams.count
        }()
        if needsImplForward, let body = updated.body {
            let implName = name + "Impl"
            let forwarder = KoParamImplForwardRewriter(
                implName: implName,
                forwardParams: plan.originalParams
            )
            updated = updated.with(\.body, forwarder.visit(body))
        }

        return DeclSyntax(super.visit(updated))
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        guard rewriteCallSites else { return super.visit(node) }
        guard let methodName = KoParamCallMatcher.methodName(from: node.calledExpression),
              methodName.hasPrefix("ko_"),
              !methodName.hasPrefix("ko_objc_"),
              !methodName.hasSuffix("Impl"),
              KoParamCallRewriteGuard.mayRewrite(methodName: methodName, node: node),
              let plan = catalog.plan(for: node, methodName: methodName)
        else {
            return super.visit(node)
        }

        let rewritten = KoParamCallArgumentBuilder.rewriteCall(node, plan: plan)
        return ExprSyntax(rewritten)
    }
}

enum KoParamCallMatcher {
    /// 取成员链最外层被调用的 `ko_*` 名（`KoX.ko_holder.ko_method` → `ko_method`）。
    static func methodName(from expression: ExprSyntax) -> String? {
        if let member = expression.as(MemberAccessExprSyntax.self) {
            let name = member.declName.baseName.text
            if name.hasPrefix("ko_"), looksLikeMethodCallee(name) {
                return name
            }
            if let base = member.base {
                return methodName(from: ExprSyntax(base))
            }
            return nil
        }
        if let ref = expression.as(DeclReferenceExprSyntax.self) {
            let name = ref.baseName.text
            return name.hasPrefix("ko_") ? name : nil
        }
        return nil
    }

    /// `ko_shared` / `ko_952_6` 等为 holder 属性，不是本次调用的方法名。
    private static func looksLikeMethodCallee(_ name: String) -> Bool {
        if name.hasPrefix("ko_objc_") { return true }
        let holderNames: Set<String> = [
            "ko_shared", "ko_default", "ko_live", "ko_current", "ko_active", "ko_instance",
        ]
        if holderNames.contains(name) { return false }
        if isRegroupHolderProperty(name) { return false }
        return name.hasPrefix("ko_")
    }

    /// regroup 懒加载 holder：`ko_a1b_2`、`ko_952_6`
    private static func isRegroupHolderProperty(_ name: String) -> Bool {
        guard name.hasPrefix("ko_") else { return false }
        let body = name.dropFirst(3)
        guard body.contains("_") else { return false }
        let parts = body.split(separator: "_", omittingEmptySubsequences: false)
        guard parts.count == 2 else { return false }
        return parts[0].allSatisfy { $0.isHexDigit || $0.isLetter }
            && parts[1].allSatisfy(\.isNumber)
    }

    /// `KoR887_0.ko_foo(...)` 形式视为 static 调用。
    static func isStaticCall(_ expression: ExprSyntax) -> Bool {
        guard let member = expression.as(MemberAccessExprSyntax.self),
              let base = member.base,
              let ref = base.as(DeclReferenceExprSyntax.self)
        else { return false }
        let typeName = ref.baseName.text
        return typeName.hasPrefix("KoR") && typeName.first?.isUppercase == true
    }

    /// 将调用点实参绑定到声明参数（支持旧 label/name、首参省略 label、跳过中间仅 label 形参）。
    static func bindings(
        from call: FunctionCallExprSyntax,
        declarationParams: [KoParamSpec],
        trailingClosure: ClosureExprSyntax? = nil
    ) -> [String: ExprSyntax] {
        var result: [String: ExprSyntax] = [:]
        var usedNames = Set<String>()

        for argument in call.arguments {
            guard let label = argument.label?.text, label != "_" else { continue }
            let expr = callArgumentExpression(argument.expression)
            if let param = declarationParams.first(where: {
                !usedNames.contains($0.name)
                    && KoParamCallArgumentBuilder.matchesCallLabel(label, param: $0)
                    && KoParamCallArgumentBuilder.acceptsCallExpression(expr, for: $0)
            }) {
                result[param.name] = expr
                usedNames.insert(param.name)
                continue
            }
            // 旧 label（如 `for:`）与现声明不一致时，按实参变量名绑到同名形参（`for: webView` → `bundle webView`）。
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
               let param = declarationParams.first(where: { $0.name == id && !usedNames.contains($0.name) })
            {
                result[param.name] = expr
                usedNames.insert(param.name)
                continue
            }
            if let param = declarationParams.first(where: {
                !usedNames.contains($0.name) && !$0.isClosure
                    && KoParamCallArgumentBuilder.acceptsCallExpression(expr, for: $0)
            }) {
                result[param.name] = expr
                usedNames.insert(param.name)
            }
        }

        let unlabeledExprs: [ExprSyntax] = call.arguments.compactMap { argument in
            if let label = argument.label?.text, label != "_" { return nil }
            return callArgumentExpression(argument.expression)
        }

        var paramIndex = 0
        for expr in unlabeledExprs {
            if let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text {
                if let target = declarationParams.first(where: {
                    !usedNames.contains($0.name)
                        && KoParamCallArgumentBuilder.matchesDictionaryArgumentName(id, param: $0)
                }) {
                    result[target.name] = expr
                    usedNames.insert(target.name)
                    continue
                }
                if let target = declarationParams.first(where: {
                    !usedNames.contains($0.name)
                        && KoParamCallArgumentBuilder.matchesDataArgumentName(id, param: $0)
                }) {
                    result[target.name] = expr
                    usedNames.insert(target.name)
                    continue
                }
                if let target = declarationParams.first(where: { $0.name == id && !usedNames.contains($0.name) }) {
                    result[target.name] = expr
                    usedNames.insert(target.name)
                    continue
                }
            }
            if let target = declarationParams.first(where: { param in
                !usedNames.contains(param.name) && !param.isTrailingClosureParam
                    && KoParamCallArgumentBuilder.acceptsCallExpression(expr, for: param)
            }) {
                result[target.name] = expr
                usedNames.insert(target.name)
                continue
            }
            while paramIndex < declarationParams.count {
                let param = declarationParams[paramIndex]
                paramIndex += 1
                if usedNames.contains(param.name) || param.isTrailingClosureParam { continue }
                // 历史调用点常省略外部 label（如 `ko_webEval(vc, script)`）。
                result[param.name] = expr
                usedNames.insert(param.name)
                break
            }
        }

        if let trailingClosure {
            if let closureParam = declarationParams.last(where: { $0.isClosure && !usedNames.contains($0.name) }) {
                result[closureParam.name] = ExprSyntax(trailingClosure)
            } else if let target = declarationParams.reversed().first(where: { $0.isClosure && result[$0.name] == nil }) {
                result[target.name] = ExprSyntax(trailingClosure)
            }
        }

        return result
    }

    private static func callArgumentExpression(_ expression: ExprSyntax) -> ExprSyntax {
        if let inoutExpr = expression.as(InOutExprSyntax.self) {
            return ExprSyntax(inoutExpr.expression)
        }
        return expression
    }

    /// 兼容旧 API：声明参数即绑定目标。
    static func bindings(
        from call: FunctionCallExprSyntax,
        originalParams: [KoParamSpec],
        trailingClosure: ClosureExprSyntax? = nil
    ) -> [String: ExprSyntax] {
        bindings(from: call, declarationParams: originalParams, trailingClosure: trailingClosure)
    }
}

private extension SyntaxProtocol {
    var trimmedDescription: String {
        description.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
