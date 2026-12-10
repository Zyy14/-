import SwiftSyntax

/// static / value-type 方法体：去掉 `[weak self]`、`guard let self else { return }` 等（AST）。
final class KoRegroupBodyCaptureRewriter: KoSyntaxRewriterBase {
    private let removeObserverSelf: Bool
    private let replaceSelfAccess: String?
    private let stripOptionalSelfBinding: Bool
    private let notificationObserverTarget: String?

    init(sourceFile: KoSourceFile, classPlan: KoRegroupClassPlan, regroupPlan: KoRegroupPlan? = nil) {
        switch classPlan.form {
        case .staticMethods:
            self.removeObserverSelf = true
            self.replaceSelfAccess = nil
        case .singleton:
            self.removeObserverSelf = false
            self.replaceSelfAccess = "\(classPlan.className).\(classPlan.koSingletonName)"
        case .instance:
            self.removeObserverSelf = false
            self.replaceSelfAccess = nil
        }
        self.stripOptionalSelfBinding = classPlan.form == .staticMethods || classPlan.typeKind != .class
        self.notificationObserverTarget = regroupPlan.flatMap {
            KoRegroupNotificationObserverRepair.resolveTarget(regroupPlan: $0, text: sourceFile.text)
        }
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: GuardStmtSyntax) -> StmtSyntax {
        guard stripOptionalSelfBinding else { return super.visit(node) }
        let filtered = filterSelfBindingConditions(node.conditions)
        guard !filtered.isEmpty else { return super.visit(node) }
        if filtered.count != node.conditions.count {
            return super.visit(node.with(\.conditions, filtered))
        }
        return super.visit(node)
    }

    override func visit(_ node: IfExprSyntax) -> ExprSyntax {
        guard stripOptionalSelfBinding else { return super.visit(node) }
        if isSelfOnlyIf(node) {
            let bodyItems = node.body.statements
            if bodyItems.count == 1,
               let expr = bodyItems.first?.item.as(ExprSyntax.self)
            {
                return super.visit(expr)
            }
        }
        let filtered = filterSelfBindingConditions(node.conditions)
        if filtered.count != node.conditions.count {
            if filtered.isEmpty, isSelfOnlyIf(node) {
                return super.visit(node)
            }
            if !filtered.isEmpty {
                return super.visit(ExprSyntax(node.with(\.conditions, filtered)))
            }
        }
        return super.visit(node)
    }

    override func visit(_ node: CodeBlockItemListSyntax) -> CodeBlockItemListSyntax {
        var items: [CodeBlockItemSyntax] = []
        for item in node {
            if stripOptionalSelfBinding,
               item.description.trimmingCharacters(in: .whitespacesAndNewlines).hasPrefix("if self == nil")
            {
                continue
            }
            if stripOptionalSelfBinding,
               let ifExpr = selfIfExpr(in: item),
               isSelfNilCheckIf(ifExpr)
            {
                continue
            }
            if stripOptionalSelfBinding,
               let varDecl = item.item.as(VariableDeclSyntax.self),
               isSelfForceUnwrapBinding(varDecl)
            {
                continue
            }
            if stripOptionalSelfBinding,
               let ifExpr = selfIfExpr(in: item),
               isSelfOnlyIf(ifExpr)
            {
                items.append(contentsOf: ifExpr.body.statements)
                continue
            }
            if let guardStmt = item.item.as(GuardStmtSyntax.self) {
                if isRemovableGuardLetSelf(guardStmt) { continue }
                if stripOptionalSelfBinding, isSelfOnlyGuard(guardStmt) { continue }
            }
            items.append(item)
        }
        let filtered = CodeBlockItemListSyntax(items)
        return super.visit(filtered)
    }

    override func visit(_ node: ClosureExprSyntax) -> ExprSyntax {
        guard var signature = node.signature,
              var clause = signature.capture
        else {
            return super.visit(node)
        }
        var items = Array(clause.items)
        let before = items.count
        items.removeAll { capture in
            capture.description.contains("weak") && capture.description.contains("self")
        }
        guard before != items.count else { return super.visit(node) }
        if items.isEmpty {
            signature = signature.with(\.capture, nil)
        } else {
            clause = clause.with(\.items, ClosureCaptureListSyntax(items))
            signature = signature.with(\.capture, clause)
        }
        return super.visit(ExprSyntax(node.with(\.signature, signature)))
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        if removeObserverSelf,
           let member = node.calledExpression.as(MemberAccessExprSyntax.self),
           member.declName.baseName.text == "removeObserver",
           member.base?.as(MemberAccessExprSyntax.self)?.declName.baseName.text == "default",
           member.base?.as(MemberAccessExprSyntax.self)?.base?.as(DeclReferenceExprSyntax.self)?.baseName.text
               == "NotificationCenter",
           node.arguments.count == 1,
           node.arguments.first?.expression.as(DeclReferenceExprSyntax.self)?.baseName.text == "self",
           let target = notificationObserverTarget,
           let targetExpr = KoRegroupExprParser.parse(target)
        {
            var items = Array(node.arguments)
            items[0] = items[0].with(\.expression, targetExpr)
            return super.visit(node.with(\.arguments, LabeledExprListSyntax(items)))
        }
        return super.visit(node)
    }

    override func visit(_ node: MemberAccessExprSyntax) -> ExprSyntax {
        if let replacement = replaceSelfAccess,
           isSelfReceiver(node.base),
           let selfExpr = KoRegroupExprParser.parse(replacement)
        {
            return super.visit(ExprSyntax(node.with(\.base, selfExpr)))
        }
        return super.visit(node)
    }

    private func isSelfOnlyIf(_ node: IfExprSyntax) -> Bool {
        !node.conditions.isEmpty && node.conditions.allSatisfy { isSelfBindingCondition($0) }
    }

    private func isSelfNilCheckIf(_ node: IfExprSyntax) -> Bool {
        isSelfNilConditionList(node.conditions)
    }

    private func isSelfNilCheckIf(_ conditions: ConditionElementListSyntax) -> Bool {
        isSelfNilConditionList(conditions)
    }

    private func isSelfNilConditionList(_ conditions: ConditionElementListSyntax) -> Bool {
        for element in conditions {
            let text = element.trimmedDescription
            if text == "self == nil" || text.hasPrefix("self == nil ") {
                return true
            }
        }
        return false
    }

    private func selfEqualsNilCondition(_ expr: ExprSyntax) -> Bool {
        if expr.trimmedDescription == "self == nil" { return true }
        if let binary = expr.as(InfixOperatorExprSyntax.self),
           let op = binary.operator.as(BinaryOperatorExprSyntax.self),
           op.operator.text == "==",
           isSelfReceiver(binary.leftOperand),
           binary.rightOperand.as(NilLiteralExprSyntax.self) != nil
        {
            return true
        }
        if let seq = expr.as(SequenceExprSyntax.self) {
            let items = Array(seq.elements)
            guard items.count == 3,
                  let op = items[1].as(BinaryOperatorExprSyntax.self),
                  op.operator.text == "=="
            else { return false }
            return isSelfReceiver(items[0]) && items[2].as(NilLiteralExprSyntax.self) != nil
        }
        return false
    }

    private func isSelfForceUnwrapBinding(_ node: VariableDeclSyntax) -> Bool {
        guard node.bindings.count == 1,
              let initVal = node.bindings.first?.initializer?.value
        else { return false }
        var current: ExprSyntax = initVal
        while let force = current.as(ForceUnwrapExprSyntax.self) {
            current = ExprSyntax(force.expression)
        }
        return current.as(DeclReferenceExprSyntax.self)?.baseName.text == "self"
    }

    private func selfIfExpr(in item: CodeBlockItemSyntax) -> IfExprSyntax? {
        if let ifExpr = item.item.as(IfExprSyntax.self) { return ifExpr }
        if let exprStmt = item.item.as(ExpressionStmtSyntax.self) {
            return exprStmt.expression.as(IfExprSyntax.self)
        }
        return nil
    }

    private func isSelfOnlyGuard(_ node: GuardStmtSyntax) -> Bool {
        !node.conditions.isEmpty && node.conditions.allSatisfy { isSelfBindingCondition($0) }
    }

    private func isRemovableGuardLetSelf(_ node: GuardStmtSyntax) -> Bool {
        guard node.conditions.count == 1,
              let condition = node.conditions.first?.condition.as(OptionalBindingConditionSyntax.self),
              condition.bindingSpecifier.tokenKind == .keyword(.let),
              condition.pattern.as(IdentifierPatternSyntax.self)?.identifier.text == "self"
        else {
            return false
        }
        let body = node.body.statements
        if body.count == 1, body.first?.item.is(ReturnStmtSyntax.self) == true {
            return true
        }
        return body.allSatisfy { $0.item.description.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
    }

    private func isSelfReceiver(_ expr: ExprSyntax?) -> Bool {
        guard let expr else { return false }
        var current: ExprSyntax? = expr
        while let optional = current?.as(OptionalChainingExprSyntax.self) {
            current = optional.expression
        }
        return current?.as(DeclReferenceExprSyntax.self)?.baseName.text == "self"
    }

    private func filterSelfBindingConditions(
        _ conditions: ConditionElementListSyntax
    ) -> ConditionElementListSyntax {
        ConditionElementListSyntax(conditions.filter { !isSelfBindingCondition($0) })
    }

    private func isSelfBindingCondition(_ element: ConditionElementListSyntax.Element) -> Bool {
        guard let optional = element.condition.as(OptionalBindingConditionSyntax.self),
              optional.bindingSpecifier.tokenKind == .keyword(.let)
        else {
            return false
        }
        if optional.pattern.as(IdentifierPatternSyntax.self)?.identifier.text == "self" {
            return true
        }
        if let initExpr = optional.initializer?.value,
           isSelfReceiver(ExprSyntax(initExpr))
        {
            return true
        }
        return false
    }
}
