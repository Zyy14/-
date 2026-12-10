import SwiftSyntax

enum KoControlFlowGuardAnalysis {
    static func hasOptionalBinding(_ conditions: ConditionElementListSyntax) -> Bool {
        conditions.contains { element in
            element.condition.is(OptionalBindingConditionSyntax.self)
        }
    }

    static func bindingNames(in conditions: ConditionElementListSyntax) -> [String] {
        var names: [String] = []
        for element in conditions {
            if let binding = element.condition.as(OptionalBindingConditionSyntax.self),
               let pattern = binding.pattern.as(IdentifierPatternSyntax.self)
            {
                names.append(pattern.identifier.text)
                continue
            }
            if let matching = element.condition.as(MatchingPatternConditionSyntax.self) {
                names.append(contentsOf: PatternBindingNameCollector.collect(from: matching.pattern))
            }
        }
        return names
    }

    private final class PatternBindingNameCollector: SyntaxVisitor {
        private(set) var names: [String] = []
        private var bindingDepth = 0

        static func collect(from pattern: PatternSyntax) -> [String] {
            let collector = PatternBindingNameCollector(viewMode: .sourceAccurate)
            collector.walk(Syntax(pattern))
            return collector.names
        }

        override func visit(_ node: ValueBindingPatternSyntax) -> SyntaxVisitorContinueKind {
            bindingDepth += 1
            return .visitChildren
        }

        override func visitPost(_ node: ValueBindingPatternSyntax) {
            bindingDepth -= 1
        }

        override func visit(_ node: IdentifierPatternSyntax) -> SyntaxVisitorContinueKind {
            if bindingDepth > 0 {
                names.append(node.identifier.text)
            }
            return .skipChildren
        }
    }

    static func isSimpleElseBody(_ source: String) -> Bool {
        KoControlFlowSyntaxAnalysis.isSimpleElseBody(source)
    }

    static func tailSources(after guardItem: CodeBlockItemSyntax, in list: CodeBlockItemListSyntax) -> [String] {
        let array = Array(list)
        guard let index = array.firstIndex(where: { $0.id == guardItem.id }) else { return [] }
        return array.dropFirst(index + 1).map(\.trimmedDescription)
    }

    static func tailItems(after guardItem: CodeBlockItemSyntax, in list: CodeBlockItemListSyntax) -> [CodeBlockItemSyntax] {
        let array = Array(list)
        guard let index = array.firstIndex(where: { $0.id == guardItem.id }) else { return [] }
        return Array(array.dropFirst(index + 1))
    }

    static func endUtf8Offset(
        guardNode: GuardStmtSyntax,
        tailItems: [CodeBlockItemSyntax]
    ) -> Int {
        if let lastTail = tailItems.last {
            return lastTail.endPositionBeforeTrailingTrivia.utf8Offset
        }
        return guardNode.endPositionBeforeTrailingTrivia.utf8Offset
    }
}

enum KoControlFlowSwitchAnalysis {
    static func flattenCases(_ node: SwitchExprSyntax) -> [KoControlFlowBranch] {
        var branches: [KoControlFlowBranch] = []
        var sawDefault = false
        for element in node.cases {
            guard let switchCase = element.as(SwitchCaseSyntax.self) else { continue }
            if switchCase.attribute != nil { return [] }

            let bodyText = switchCase.statements.trimmedDescription
            let lineCount = bodyText
                .components(separatedBy: "\n")
                .filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }
                .count

            switch switchCase.label {
            case .default:
                if sawDefault { return [] }
                sawDefault = true
                if KoControlFlowSyntaxAnalysis.statementsContainIfConfig(switchCase.statements) {
                    return []
                }
                branches.append(
                    KoControlFlowBranch(
                        conditionText: nil,
                        bodySource: bodyText,
                        bodyLineCount: max(lineCount, 1),
                        isDefaultCase: true
                    )
                )
            case .case(let labelSyntax):
                if sawDefault { return [] }
                if labelSyntax.caseItems.contains(where: { $0.whereClause != nil }) { return [] }
                let labels = extractLiteralLabels(from: labelSyntax)
                if labels.isEmpty { return [] }
                let matchExpr = labels.map { "\"\($0)\"" }.joined(separator: ", ")
                branches.append(
                    KoControlFlowBranch(
                        conditionText: matchExpr,
                        bodySource: bodyText,
                        bodyLineCount: max(lineCount, 1),
                        switchLabels: labels
                    )
                )
            }
        }
        return branches
    }

    static func isEligibleSwitch(_ node: SwitchExprSyntax) -> Bool {
        if KoControlFlowSafety.isTransformedSwitch(node) { return false }
        if KoControlFlowSyntaxAnalysis.switchHasExclusion(node) { return false }
        return true
    }

    static func isSimpleSubject(_ subject: ExprSyntax) -> Bool {
        if subject.is(DeclReferenceExprSyntax.self) { return true }
        if let member = subject.as(MemberAccessExprSyntax.self) {
            return member.base != nil
        }
        return false
    }

    private static func extractLiteralLabels(from label: SwitchCaseLabelSyntax) -> [String] {
        var labels: [String] = []
        for item in label.caseItems {
            guard item.whereClause == nil else { return [] }
            guard let pattern = item.pattern.as(ExpressionPatternSyntax.self) else { return [] }
            let expr = pattern.expression
            if let literal = expr.as(StringLiteralExprSyntax.self),
               let text = literal.representedLiteralValue,
               !text.isEmpty
            {
                labels.append(text)
                continue
            }
            return []
        }
        return labels
    }
}

enum KoControlFlowIfAnalysis {
    static func isRootOfIfChain(_ node: IfExprSyntax) -> Bool {
        var current: Syntax? = Syntax(node)
        while let parent = current?.parent {
            if let parentIf = parent.as(IfExprSyntax.self),
               case .ifExpr(let child)? = parentIf.elseBody,
               child.id == node.id
            {
                return false
            }
            current = parent
        }
        return true
    }

    static func flattenBranches(_ node: IfExprSyntax) -> [KoControlFlowBranch] {
        var result: [KoControlFlowBranch] = []
        var current: IfExprSyntax? = node
        while let item = current {
            let cond = item.conditions.trimmedDescription
            let bodyText = item.body.statements.trimmedDescription
            let lineCount = bodyText
                .components(separatedBy: "\n")
                .filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }
                .count
            result.append(
                KoControlFlowBranch(
                    conditionText: cond.isEmpty ? nil : cond,
                    bodySource: bodyText,
                    bodyLineCount: max(lineCount, 1)
                )
            )
            switch item.elseBody {
            case .ifExpr(let next):
                current = next
            case .codeBlock(let block):
                let elseText = block.statements.trimmedDescription
                let elseLines = elseText
                    .components(separatedBy: "\n")
                    .filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }
                    .count
                result.append(
                    KoControlFlowBranch(
                        conditionText: nil,
                        bodySource: elseText,
                        bodyLineCount: max(elseLines, 1)
                    )
                )
                current = nil
            case nil:
                current = nil
            }
        }
        return result
    }

    static func siteKind(branches: [KoControlFlowBranch]) -> KoControlFlowSiteKind {
        if branches.count == 1 { return .simpleIf }
        if branches.count == 2, branches[1].conditionText == nil { return .ifElse }
        return .ifElseIfChain
    }

    /// `if let` 条件绑定在分支体内被引用时，flag+switch 改写会泄漏作用域。
    static func losesBindingScope(root: IfExprSyntax) -> Bool {
        KoControlFlowSyntaxAnalysis.losesBindingScope(root: root)
    }

    static func losesBindingScope(branches: [KoControlFlowBranch]) -> Bool {
        KoControlFlowSyntaxAnalysis.losesBindingScope(branches: branches)
    }
}

enum KoControlFlowSyntaxExtract {
    static func ifExpr(from item: CodeBlockItemSyntax) -> IfExprSyntax? {
        switch item.item {
        case .expr(let expr):
            return expr.as(IfExprSyntax.self)
        case .stmt(let stmt):
            if let ifExpr = stmt.as(IfExprSyntax.self) { return ifExpr }
            if let exprStmt = stmt.as(ExpressionStmtSyntax.self) {
                return exprStmt.expression.as(IfExprSyntax.self)
            }
            return nil
        case .decl:
            return nil
        }
    }

    static func guardStmt(from item: CodeBlockItemSyntax) -> GuardStmtSyntax? {
        guard case .stmt(let stmt) = item.item else { return nil }
        return stmt.as(GuardStmtSyntax.self)
    }

    static func switchExpr(from item: CodeBlockItemSyntax) -> SwitchExprSyntax? {
        switch item.item {
        case .expr(let expr):
            return expr.as(SwitchExprSyntax.self)
        case .stmt(let stmt):
            if let switchExpr = stmt.as(SwitchExprSyntax.self) { return switchExpr }
            if let exprStmt = stmt.as(ExpressionStmtSyntax.self) {
                return exprStmt.expression.as(SwitchExprSyntax.self)
            }
            return nil
        case .decl:
            return nil
        }
    }

    static func enclosingBlockItemList(for item: CodeBlockItemSyntax) -> CodeBlockItemListSyntax? {
        item.parent?.as(CodeBlockItemListSyntax.self)
    }
}
