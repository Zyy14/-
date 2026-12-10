import SwiftSyntax

/// 避免改写会导致 SwiftSyntax 崩溃或语义错误的调用形态。
enum KoParamCallRewriteGuard {
    /// `#selector(Type.ko_objc_foo(_:))` 内的引用不是普通调用。
    static func mayRewrite(methodName: String, node: FunctionCallExprSyntax) -> Bool {
        if methodName.hasPrefix("ko_objc_") { return false }
        if isInsideSelector(node) { return false }
        if isInsideStringInterpolation(node) { return false }
        if isSelectorArgumentExpression(node) { return false }
        if isInsideParamUseInsertBlock(node),
           KoCallSiteSyncExclusions.methodNames.contains(methodName)
        {
            return false
        }
        return true
    }

    /// 门面内「形参同名完整转发」：实参个数已满且均为当前函数形参名时才跳过 sync（避免 `ko_dict(host)` 被误跳过）。
    /// `KoDelegates` 等 wrapper 里 `ko_foo(gestureRecognizer)` 在增参/改 label 后仍须 sync，不能仅因实参是形参名就跳过。
    static func isCompleteParameterForward(
        _ node: FunctionCallExprSyntax,
        plan: KoParamTransformPlan
    ) -> Bool {
        if KoParamCallArgumentBuilder.isShuffleOnlyPlan(plan) {
            return false
        }
        if case .augment = plan.mode, plan.params.contains(where: \.isSynthetic) {
            return false
        }
        let regular = plan.params.callSiteRegularParams
        let filled = node.arguments.count + (node.trailingClosure != nil ? 1 : 0)
        // 参数包装后声明只剩 bundle 一位，旧的多 label 调用（enable+type 等）不能视为完整转发。
        if case .wrap = plan.mode {
            if filled != regular.count { return false }
            let legacyLabels = plan.wrappedSourceParams.filter { !$0.isClosure && !$0.isUnlabeled && $0.label != "_" }
            let matchedLegacy = legacyLabels.filter {
                KoParamCallArgumentBuilder.callHasLabelForSync($0.label, orName: $0.name, in: node)
            }.count
            if matchedLegacy >= 2 { return false }
        }
        guard let funcDecl = enclosingFunctionDecl(containing: Syntax(node)) else { return false }
        let paramNames = functionParameterNames(funcDecl)
        guard !paramNames.isEmpty else { return false }
        for argument in node.arguments {
            guard let label = argument.label?.text, label != "_" else { continue }
            guard let param = plan.params.first(where: {
                KoParamCallArgumentBuilder.matchesCallLabel(label, param: $0)
            }) else { continue }
            if KoParamCallArgumentBuilder.hasEnclosingParameterLabelCollision(
                call: node,
                argumentLabel: label,
                argumentExpr: ExprSyntax(argument.expression)
            ),
               KoParamCallArgumentBuilder.shouldPatchLabeledBindingMismatch(
                   expr: ExprSyntax(argument.expression),
                   param: param,
                   plan: plan,
                   call: node
               )
            {
                return false
            }
        }
        guard filled >= regular.count else { return false }

        let bindings = KoParamCallMatcher.bindings(
            from: node,
            declarationParams: plan.params,
            trailingClosure: node.trailingClosure
        )
        for spec in regular {
            if spec.isSynthetic {
                if !KoParamCallArgumentBuilder.paramIsSatisfied(spec, in: node, bindings: bindings) {
                    return false
                }
                continue
            }
            if !spec.isUnlabeled,
               !KoParamCallArgumentBuilder.callHasLabelForSync(spec.label, orName: spec.name, in: node)
            {
                return false
            }
        }

        var valueArgs = 0
        for argument in node.arguments {
            let expr = argument.expression
            if expr.as(ClosureExprSyntax.self) != nil { continue }
            if let label = argument.label?.text, label != "_",
               let param = plan.params.first(where: {
                   KoParamCallArgumentBuilder.matchesCallLabel(label, param: $0)
               }),
               KoParamCallArgumentBuilder.shouldPatchLabeledBindingMismatch(
                   expr: ExprSyntax(expr),
                   param: param,
                   plan: plan,
                   call: node
               )
            {
                return false
            }
            valueArgs += 1
            guard let id = expr.as(DeclReferenceExprSyntax.self)?.baseName.text,
                  paramNames.contains(id)
            else {
                return false
            }
        }
        return valueArgs > 0
    }

    /// param_use 模板插入块内的 `ko_set`/`ko_get` 已由通道改写，勿再 sync（避免 `ko_set(key, _)` 等）。
    /// 仅按同一 `CodeBlockItemList` 内 begin/end 注释行的先后顺序判断，不能用祖先 `description`（会误伤整文件/整类型）。
    private static func isInsideParamUseInsertBlock(_ node: FunctionCallExprSyntax) -> Bool {
        guard let item = enclosingCodeBlockItem(containing: Syntax(node)),
              let list = item.parent?.as(CodeBlockItemListSyntax.self)
        else {
            return false
        }
        let begin = KoParamUseTemplateLoader.insertBeginMarker
        let end = KoParamUseTemplateLoader.insertEndMarker
        var inside = false
        for sibling in list {
            if codeBlockItemHasMarker(sibling, marker: begin) {
                inside = true
            }
            if sibling.id == item.id {
                return inside
            }
            if codeBlockItemHasMarker(sibling, marker: end) {
                inside = false
            }
        }
        return false
    }

    private static func enclosingCodeBlockItem(containing node: Syntax) -> CodeBlockItemSyntax? {
        var current: Syntax? = node
        while let parent = current?.parent {
            if let item = parent.as(CodeBlockItemSyntax.self) {
                return item
            }
            current = parent
        }
        return nil
    }

    private static func codeBlockItemHasMarker(_ item: CodeBlockItemSyntax, marker: String) -> Bool {
        if item.leadingTrivia.description.contains(marker) { return true }
        if item.trailingTrivia.description.contains(marker) { return true }
        if item.description.contains(marker) { return true }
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

    private static func functionParameterNames(_ funcDecl: FunctionDeclSyntax) -> Set<String> {
        var names = Set<String>()
        for param in funcDecl.signature.parameterClause.parameters {
            if let second = param.secondName?.text {
                names.insert(second)
            } else if param.firstName.text != "_" {
                names.insert(param.firstName.text)
            }
        }
        return names
    }

    static func mayRewrite(methodName: String, memberAccess: MemberAccessExprSyntax) -> Bool {
        if methodName.hasPrefix("ko_objc_") { return false }
        if isInsideSelector(memberAccess) { return false }
        if isInsideStringInterpolation(memberAccess) { return false }
        return true
    }

    /// `#selector(Foo.ko_objc_bar(_:))` 里 `ko_objc_bar(_:)` 会被解析成 FunctionCallExpr。
    private static func isSelectorArgumentExpression(_ node: FunctionCallExprSyntax) -> Bool {
        guard let parent = node.parent?.parent else { return false }
        return parent.as(MacroExpansionExprSyntax.self)?.macroName.text == "selector"
    }

    private static func isInsideSelector(_ node: some SyntaxProtocol) -> Bool {
        var current: Syntax? = Syntax(node)
        while let parent = current?.parent {
            if let macro = parent.as(MacroExpansionExprSyntax.self),
               macro.macroName.text == "selector" {
                return true
            }
            current = parent
        }
        return false
    }

    private static func isInsideStringInterpolation(_ node: some SyntaxProtocol) -> Bool {
        var current: Syntax? = Syntax(node)
        while let parent = current?.parent {
            if let literal = parent.as(StringLiteralExprSyntax.self),
               literal.segments.contains(where: { if case .stringSegment = $0 { return false }; return true }) {
                return true
            }
            current = parent
        }
        return false
    }
}
