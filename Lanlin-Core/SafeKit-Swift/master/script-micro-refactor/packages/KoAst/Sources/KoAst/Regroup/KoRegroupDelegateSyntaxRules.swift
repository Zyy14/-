import SwiftParser
import SwiftSyntax

/// 共享 delegate / observer 改写规则（文件级与搬迁方法体级）。
enum KoRegroupDelegateSyntaxRules {
    static func assignmentReplacement(
        propertyName: String,
        memberChainDescription: String,
        delegateByProtocol: [String: String],
        receiverOwnerType: String? = nil
    ) -> String? {
        switch propertyName {
        case "navigationDelegate":
            return delegateByProtocol["WKNavigationDelegate"]
        case "uiDelegate":
            return delegateByProtocol["WKUIDelegate"]
        case "delegate":
            return definitiveDelegateReplacement(
                memberChainDescription: memberChainDescription,
                delegateByProtocol: delegateByProtocol,
                receiverOwnerType: receiverOwnerType
            )
        default:
            return nil
        }
    }

    /// `navigationDelegate` / `uiDelegate` 或能确定 receiver 协议类型的 `.delegate`。
    static func isDefinitiveProtocolDelegateAssignment(
        propertyName: String,
        memberChainDescription: String,
        receiverOwnerType: String? = nil
    ) -> Bool {
        switch propertyName {
        case "navigationDelegate", "uiDelegate":
            return true
        case "delegate":
            return hasDefinitiveDelegateContext(
                memberChainDescription: memberChainDescription,
                receiverOwnerType: receiverOwnerType
            )
        default:
            return false
        }
    }

    private static let skProductsRequestDelegateReceivers: Set<String> = [
        "built", "request", "req", "activeRequest", "productRequest", "productsRequest",
    ]

    private static func definitiveDelegateReplacement(
        memberChainDescription: String,
        delegateByProtocol: [String: String],
        receiverOwnerType: String?
    ) -> String? {
        guard hasDefinitiveDelegateContext(
            memberChainDescription: memberChainDescription,
            receiverOwnerType: receiverOwnerType
        ) else { return nil }
        if let ownerType = receiverOwnerType,
           let proto = delegateProtocol(forOwnerType: ownerType)
        {
            return delegateByProtocol[proto]
        }
        let chain = memberChainDescription
        if chain.contains("interactivePopGestureRecognizer") {
            return delegateByProtocol["UIGestureRecognizerDelegate"]
        }
        if chain.contains("cfg") || chain.contains("Adjust") {
            return delegateByProtocol["AdjustDelegate"]
        }
        return delegateByProtocol["SKProductsRequestDelegate"]
    }

    private static func hasDefinitiveDelegateContext(
        memberChainDescription: String,
        receiverOwnerType: String?
    ) -> Bool {
        if let ownerType = receiverOwnerType,
           delegateProtocol(forOwnerType: ownerType) != nil
        {
            return true
        }
        let chain = memberChainDescription
        if chain.contains("interactivePopGestureRecognizer") { return true }
        if chain.contains("cfg") || chain.contains("Adjust") { return true }
        if chain.contains("request") || chain.contains("Request") || chain.contains("ProductsRequest") {
            return true
        }
        if let base = receiverBaseName(forDelegateMemberChain: chain),
           skProductsRequestDelegateReceivers.contains(base)
        {
            return true
        }
        return false
    }

    private static func receiverBaseName(forDelegateMemberChain chain: String) -> String? {
        for suffix in ["?.delegate", "!.delegate", ".delegate"] {
            guard chain.hasSuffix(suffix) else { continue }
            var base = String(chain.dropLast(suffix.count))
            while base.hasSuffix("!") || base.hasSuffix("?") {
                base = String(base.dropLast())
            }
            return base.isEmpty ? nil : base
        }
        return nil
    }

    static func rewriteAssignment(
        _ node: InfixOperatorExprSyntax,
        delegateByProtocol: [String: String],
        sourceText: String = ""
    ) -> ExprSyntax? {
        guard node.operator.is(AssignmentExprSyntax.self) else { return nil }
        guard let member = node.leftOperand.as(MemberAccessExprSyntax.self) else { return nil }
        let propertyName = member.declName.baseName.text
        let bindings = sourceText.isEmpty ? [:] : receiverBindings(from: sourceText)
        guard let newRight = replacementExpr(
            propertyName: propertyName,
            memberChainDescription: member.trimmedDescription,
            delegateByProtocol: delegateByProtocol,
            receiverOwnerType: receiverOwnerType(for: member, bindings: bindings)
        ) else { return nil }
        guard !shouldSkipProtocolDelegateRHS(node.rightOperand, newRight: newRight) else { return nil }
        return ExprSyntax(node.with(\.rightOperand, newRight))
    }

    /// SwiftSyntax 600+：`web.navigationDelegate = self` 为 `SequenceExprSyntax`，非 `InfixOperatorExprSyntax`。
    static func rewriteSequenceAssignment(
        _ node: SequenceExprSyntax,
        delegateByProtocol: [String: String],
        sourceText: String = ""
    ) -> ExprSyntax? {
        let elements = Array(node.elements)
        guard elements.count == 3 else { return nil }
        guard let member = elements[0].as(MemberAccessExprSyntax.self) else { return nil }
        guard elements[1].is(AssignmentExprSyntax.self) else { return nil }
        let propertyName = member.declName.baseName.text
        let bindings = sourceText.isEmpty ? [:] : receiverBindings(from: sourceText)
        guard let newRight = replacementExpr(
            propertyName: propertyName,
            memberChainDescription: member.trimmedDescription,
            delegateByProtocol: delegateByProtocol,
            receiverOwnerType: receiverOwnerType(for: member, bindings: bindings)
        ) else { return nil }
        guard !shouldSkipProtocolDelegateRHS(elements[2], newRight: newRight) else { return nil }
        var items = elements
        items[2] = newRight
        return ExprSyntax(node.with(\.elements, ExprListSyntax(items)))
    }

    /// 已为正确 holder、或显式 `nil` 解绑时不改。
    private static func shouldSkipProtocolDelegateRHS(_ expr: ExprSyntax, newRight: ExprSyntax) -> Bool {
        if expr.as(NilLiteralExprSyntax.self) != nil { return true }
        return expr.trimmedDescription == newRight.trimmedDescription
    }

    private static func replacementExpr(
        propertyName: String,
        memberChainDescription: String,
        delegateByProtocol: [String: String],
        receiverOwnerType: String? = nil
    ) -> ExprSyntax? {
        guard let replacement = assignmentReplacement(
            propertyName: propertyName,
            memberChainDescription: memberChainDescription,
            delegateByProtocol: delegateByProtocol,
            receiverOwnerType: receiverOwnerType
        ) else { return nil }
        return KoRegroupExprParser.parse(replacement)
    }

    static func rewriteObserverCalls(
        _ node: FunctionCallExprSyntax,
        delegateByProtocol: [String: String],
        methodRouting: [String: KoRegroupMethodRoute] = [:],
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) -> FunctionCallExprSyntax? {
        if let member = node.calledExpression.as(MemberAccessExprSyntax.self),
           member.declName.baseName.text == "add",
           node.arguments.count == 1,
           node.arguments.first?.expression.as(DeclReferenceExprSyntax.self)?.baseName.text == "self",
           isSKPaymentQueueAddCall(member.base)
        {
            guard let target = delegateByProtocol["SKPaymentTransactionObserver"],
                  let expr = KoRegroupExprParser.parse(target)
            else { return nil }
            var items = Array(node.arguments)
            items[0] = items[0].with(\.expression, expr)
            return node.with(\.arguments, LabeledExprListSyntax(items))
        }

        if let member = node.calledExpression.as(MemberAccessExprSyntax.self),
           member.declName.baseName.text == "add",
           node.arguments.count >= 2,
           node.arguments.first?.expression.as(DeclReferenceExprSyntax.self)?.baseName.text == "self",
           isWKScriptMessageHandlerAddCall(node)
        {
            guard let target = delegateByProtocol["WKScriptMessageHandler"],
                  let expr = KoRegroupExprParser.parse(target)
            else { return nil }
            var items = Array(node.arguments)
            items[0] = items[0].with(\.expression, expr)
            return node.with(\.arguments, LabeledExprListSyntax(items))
        }

        if let member = node.calledExpression.as(MemberAccessExprSyntax.self),
           member.declName.baseName.text == "paymentQueue",
           isRegroupedSelfReceiver(member.base),
           let rewritten = rewritePaymentQueueCall(
               node,
               delegateByProtocol: delegateByProtocol,
               methodRouting: methodRouting,
               callSiteCatalog: callSiteCatalog
           )
        {
            return rewritten
        }

        if let ref = node.calledExpression.as(DeclReferenceExprSyntax.self),
           ref.baseName.text == "paymentQueue",
           let rewritten = rewritePaymentQueueCall(
               node,
               delegateByProtocol: delegateByProtocol,
               methodRouting: methodRouting,
               callSiteCatalog: callSiteCatalog
           )
        {
            return rewritten
        }

        return nil
    }

    private static func rewritePaymentQueueCall(
        _ node: FunctionCallExprSyntax,
        delegateByProtocol: [String: String],
        methodRouting: [String: KoRegroupMethodRoute],
        callSiteCatalog: KoCallSitePlanCatalog
    ) -> FunctionCallExprSyntax? {
        let logicMethod = "ko_iapQueueUpdatedTransactions"
        if let route = methodRouting[logicMethod],
           let base = KoRegroupExprParser.parse(route.accessPath)
        {
            let callee = MemberAccessExprSyntax(
                base: base,
                declName: DeclReferenceExprSyntax(baseName: .identifier(logicMethod))
            )
            let queueExpr = paymentQueueQueueArgument(from: node.arguments)
            let transactionsExpr = paymentQueueTransactionsArgument(from: node.arguments)
            let params: [KoParamSpec]
            if let plan = callSiteCatalog.planForGeneratedCall(methodName: logicMethod, preferStatic: false) {
                params = plan.params.filter { !$0.isClosure }
            } else {
                params = routedPublicParams(for: route)
            }
            if !params.isEmpty {
                if let args = paymentQueueLogicCallArguments(
                    params: params,
                    queueExpr: queueExpr,
                    transactionsExpr: transactionsExpr
                ) {
                    return node.with(\.calledExpression, ExprSyntax(callee))
                        .with(\.arguments, LabeledExprListSyntax(args))
                }
            } else if let transactionsExpr {
                let arg = LabeledExprSyntax(expression: transactionsExpr)
                return node.with(\.calledExpression, ExprSyntax(callee))
                    .with(\.arguments, LabeledExprListSyntax([arg]))
            }
        }

        guard let observerTarget = delegateByProtocol["SKPaymentTransactionObserver"],
              let observerExpr = KoRegroupExprParser.parse(observerTarget)
        else { return nil }
        let callee = MemberAccessExprSyntax(
            base: observerExpr,
            declName: DeclReferenceExprSyntax(baseName: .identifier("paymentQueue"))
        )
        return node.with(\.calledExpression, ExprSyntax(callee))
    }

    private static func routedPublicParams(for route: KoRegroupMethodRoute) -> [KoParamSpec] {
        if route.wrapStyle == .syntheticParams, !route.syntheticParams.isEmpty {
            return KoParamCallArgumentBuilder.mergedPublicParams(
                originalParams: route.originalParams,
                syntheticParams: route.syntheticParams
            ) + route.originalParams.filter(\.isClosure)
        }
        return route.originalParams
    }

    private static func paymentQueueLogicCallArguments(
        params: [KoParamSpec],
        queueExpr: ExprSyntax?,
        transactionsExpr: ExprSyntax?
    ) -> [LabeledExprSyntax]? {
        var exprBindings: [String: ExprSyntax] = [:]
        if let queueExpr {
            exprBindings["queue"] = queueExpr
        }
        if let transactionsExpr {
            exprBindings["transactions"] = transactionsExpr
        }
        var explicitArgs: [LabeledExprSyntax] = []
        for spec in params {
            if spec.isClosure { continue }
            let expr: ExprSyntax
            if let bound = paymentQueueBoundExpression(for: spec, bindings: exprBindings) {
                expr = bound
            } else if let defaultValue = spec.defaultValue {
                expr = KoParamSyntaxFactory.parseExpr(defaultValue)
            } else if let literal = KoParamLiteralDefaults.literal(forTypeText: spec.typeText) {
                expr = KoParamSyntaxFactory.parseExpr(literal)
            } else {
                return nil
            }
            explicitArgs.append(KoParamSyntaxFactory.makeCallArgument(for: spec, expression: expr))
        }
        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }
        return explicitArgs.isEmpty ? nil : explicitArgs
    }

    private static func paymentQueueBoundExpression(
        for spec: KoParamSpec,
        bindings: [String: ExprSyntax]
    ) -> ExprSyntax? {
        for key in [spec.name, spec.label] where key != "_" {
            if let bound = bindings[key],
               KoParamCallArgumentBuilder.acceptsCallArgument(bound, for: spec)
            {
                return bound
            }
        }
        if let queue = bindings["queue"],
           KoParamCallArgumentBuilder.acceptsCallArgument(queue, for: spec)
        {
            return queue
        }
        if let transactions = bindings["transactions"],
           KoParamCallArgumentBuilder.acceptsCallArgument(transactions, for: spec)
        {
            return transactions
        }
        return nil
    }

    private static func paymentQueueQueueArgument(from arguments: LabeledExprListSyntax) -> ExprSyntax? {
        if let unlabeled = arguments.first(where: { arg in
            guard let label = arg.label?.text else { return true }
            return label == "_"
        }) {
            return ExprSyntax(unlabeled.expression)
        }
        if let labeled = arguments.first(where: { $0.label?.text == "queue" }) {
            return ExprSyntax(labeled.expression)
        }
        return nil
    }

    private static func paymentQueueTransactionsArgument(
        from arguments: LabeledExprListSyntax
    ) -> ExprSyntax? {
        if let labeled = arguments.first(where: {
            $0.label?.text == "updatedTransactions" || $0.label?.text == "transactions"
        }) {
            return ExprSyntax(labeled.expression)
        }
        if let last = arguments.last {
            return ExprSyntax(last.expression)
        }
        return nil
    }

    /// `SKPaymentQueue.default().add(self)` 或 `queue.add(self)`（`ko_iapStart` 中 `let queue = SKPaymentQueue.default()`）。
    private static func isSKPaymentQueueAddCall(_ receiver: ExprSyntax?) -> Bool {
        if isSKPaymentQueueDefaultCall(receiver) { return true }
        guard let name = receiver?.as(DeclReferenceExprSyntax.self)?.baseName.text else { return false }
        return name == "queue"
    }

    private static func isWKScriptMessageHandlerAddCall(_ node: FunctionCallExprSyntax) -> Bool {
        node.arguments.contains { $0.label?.text == "name" }
    }

    /// `self` 或 singleton 搬迁后的 `KoR*.ko_shared`（logic 类不再实现 delegate 方法）。
    private static func isRegroupedSelfReceiver(_ expr: ExprSyntax?) -> Bool {
        if isSelfReceiver(expr) { return true }
        guard let member = expr?.as(MemberAccessExprSyntax.self) else { return false }
        guard member.declName.baseName.text.hasPrefix("ko_shared") else { return false }
        guard let typeName = member.base?.as(DeclReferenceExprSyntax.self)?.baseName.text else { return false }
        return typeName.hasPrefix("KoR")
    }

    private static func isSelfReceiver(_ expr: ExprSyntax?) -> Bool {
        guard let expr else { return false }
        var current: ExprSyntax? = expr
        while let optional = current?.as(OptionalChainingExprSyntax.self) {
            current = optional.expression
        }
        return current?.as(DeclReferenceExprSyntax.self)?.baseName.text == "self"
    }

    private static func isSKPaymentQueueDefaultCall(_ expr: ExprSyntax?) -> Bool {
        guard let defaultCall = expr?.as(FunctionCallExprSyntax.self),
              let queueMember = defaultCall.calledExpression.as(MemberAccessExprSyntax.self),
              queueMember.declName.baseName.text == "default",
              queueMember.base?.as(DeclReferenceExprSyntax.self)?.baseName.text == "SKPaymentQueue"
        else { return false }
        return true
    }

    private static var receiverBindingsCache: [String: [String: String]] = [:]

    private static func receiverBindings(from source: String) -> [String: String] {
        if let cached = receiverBindingsCache[source] { return cached }
        let visitor = ReceiverTypeIndexVisitor()
        visitor.walk(Parser.parse(source: source))
        receiverBindingsCache[source] = visitor.bindings
        return visitor.bindings
    }

    private static func delegateProtocol(forOwnerType ownerType: String) -> String? {
        switch normalizeType(ownerType) {
        case "SKProductsRequest": return "SKProductsRequestDelegate"
        case "UIGestureRecognizer": return "UIGestureRecognizerDelegate"
        case "ADJConfig": return "AdjustDelegate"
        default: return nil
        }
    }

    private static func normalizeType(_ typeText: String) -> String {
        var text = typeText.trimmingCharacters(in: .whitespacesAndNewlines)
        if text.hasSuffix("?") || text.hasSuffix("!") { text = String(text.dropLast()) }
        if let genericStart = text.firstIndex(of: "<") { text = String(text[..<genericStart]) }
        return text.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private static func receiverOwnerType(
        for member: MemberAccessExprSyntax,
        bindings: [String: String]
    ) -> String? {
        guard let base = member.base else { return nil }
        if let call = base.as(FunctionCallExprSyntax.self),
           let ref = call.calledExpression.as(DeclReferenceExprSyntax.self)
        {
            return ref.baseName.text
        }
        if let ref = declReference(from: base) {
            return bindings[ref.baseName.text]
        }
        return nil
    }

    private static func declReference(from expr: ExprSyntax) -> DeclReferenceExprSyntax? {
        var current: ExprSyntax? = expr
        while let optional = current?.as(OptionalChainingExprSyntax.self) {
            current = optional.expression
        }
        return current?.as(DeclReferenceExprSyntax.self)
    }

    private final class ReceiverTypeIndexVisitor: SyntaxVisitor {
        var bindings: [String: String] = [:]

        init() { super.init(viewMode: .sourceAccurate) }

        override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
            for param in node.signature.parameterClause.parameters {
                guard let name = Self.parameterName(param) else { continue }
                let typeText = param.type.trimmedDescription
                bindings[name] = KoRegroupDelegateSyntaxRules.normalizeType(typeText)
            }
            return .visitChildren
        }

        private static func parameterName(_ param: FunctionParameterSyntax) -> String? {
            if let second = param.secondName, second.text != "_" {
                return second.text
            }
            if param.firstName.text != "_" {
                return param.firstName.text
            }
            return nil
        }

        override func visit(_ node: VariableDeclSyntax) -> SyntaxVisitorContinueKind {
            for binding in node.bindings {
                guard let name = binding.pattern.as(IdentifierPatternSyntax.self)?.identifier.text else { continue }
                let resolved: String?
                if let annotated = binding.typeAnnotation?.type.trimmedDescription {
                    resolved = KoRegroupDelegateSyntaxRules.normalizeType(annotated)
                } else if let inferred = KoRegroupDelegateSyntaxRules.inferredType(
                    fromInitializer: binding.initializer?.value,
                    bindings: bindings
                ) {
                    resolved = inferred
                } else {
                    resolved = nil
                }
                guard let resolved else { continue }
                if KoRegroupDelegateSyntaxRules.shouldPreserveReceiverBinding(
                    name: name,
                    existing: bindings[name],
                    incoming: resolved
                ) {
                    continue
                }
                bindings[name] = resolved
            }
            return .skipChildren
        }
    }

    private static func shouldPreserveReceiverBinding(name: String, existing: String?, incoming: String) -> Bool {
        guard let existing,
              skProductsRequestDelegateReceivers.contains(name),
              delegateProtocol(forOwnerType: existing) == "SKProductsRequestDelegate"
        else { return false }
        return delegateProtocol(forOwnerType: incoming) == nil
    }

    private static func inferredType(fromInitializer expr: ExprSyntax?, bindings: [String: String]) -> String? {
        guard let core = unwrapSingleExpression(expr) else { return nil }
        if let ref = core.as(DeclReferenceExprSyntax.self) {
            return bindings[ref.baseName.text]
        }
        if let call = core.as(FunctionCallExprSyntax.self),
           let ref = call.calledExpression.as(DeclReferenceExprSyntax.self)
        {
            return ref.baseName.text
        }
        if let member = core.as(MemberAccessExprSyntax.self) {
            switch member.declName.baseName.text {
            case "manager":
                return "SKProductsRequest"
            case "interactivePopGestureRecognizer":
                return "UIGestureRecognizer"
            default:
                break
            }
        }
        return nil
    }

    private static func unwrapSingleExpression(_ expr: ExprSyntax?) -> ExprSyntax? {
        guard var current = expr else { return nil }
        while let tuple = current.as(TupleExprSyntax.self), tuple.elements.count == 1 {
            current = tuple.elements.first!.expression
        }
        return current
    }
}
