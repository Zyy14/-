import Foundation
import SwiftParser
import SwiftSyntax

/// 优先基于 SwiftSyntax 的语义分析；仅在 AST 无法覆盖的边角场景回退到子串判断。
enum KoControlFlowSyntaxAnalysis {
    // MARK: - Parse helpers

    static func parseWrappedBlock(_ source: String) -> CodeBlockItemListSyntax? {
        let trimmed = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return CodeBlockItemListSyntax([]) }
        return parseFunctionBody("{\n\(trimmed)\n}")
    }

    static func parseFunctionBody(_ bodySource: String) -> CodeBlockItemListSyntax? {
        let wrapped = "func _ko_cf_probe() \(bodySource)"
        let tree = parseProbeFile(wrapped)
        guard let funcDecl = tree.statements.first?.item.as(FunctionDeclSyntax.self),
              let body = funcDecl.body
        else { return nil }
        return body.statements
    }

    static func parseIfFromConditionsText(_ conditionsText: String) -> IfExprSyntax? {
        let trimmed = conditionsText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }
        return parseIfFromConditionAndBody(condition: trimmed, bodySource: "")
    }

    static func parseIfFromConditionAndBody(condition: String, bodySource: String) -> IfExprSyntax? {
        let body = bodySource.trimmingCharacters(in: .whitespacesAndNewlines)
        let bodyBlock = body.isEmpty ? "{}" : "{\n\(body)\n}"
        let wrapped = "func _ko_cf_probe() {\n    if \(condition) \(bodyBlock)\n}"
        let tree = parseProbeFile(wrapped)
        guard let funcDecl = tree.statements.first?.item.as(FunctionDeclSyntax.self),
              let body = funcDecl.body,
              let item = body.statements.first,
              let ifExpr = KoControlFlowSyntaxExtract.ifExpr(from: item)
        else { return nil }
        return ifExpr
    }

    static func parseConditionList(_ conditionsText: String) -> ConditionElementListSyntax? {
        parseIfFromConditionsText(conditionsText)?.conditions
    }

    private static func parseProbeFile(_ source: String) -> SourceFileSyntax {
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoCFProbe.swift"),
            relativePath: "KoCFProbe.swift",
            text: source
        )
        return KoSyntaxParser.parse(file: file)
    }

    // MARK: - If binding scope

    static func losesBindingScope(root: IfExprSyntax) -> Bool {
        var current: IfExprSyntax? = root
        while let item = current {
            let bindings = KoControlFlowGuardAnalysis.bindingNames(in: item.conditions)
            if !bindings.isEmpty {
                for name in bindings where referencesIdentifier(item.body.statements, name: name) {
                    return true
                }
            }
            switch item.elseBody {
            case .ifExpr(let next):
                current = next
            case .codeBlock(let block):
                // 最终 else 分支无条件绑定，仅检查其 body 内是否引用（通常无）
                current = nil
                _ = block
            case nil:
                current = nil
            }
        }
        return false
    }

    static func losesBindingScope(branches: [KoControlFlowBranch]) -> Bool {
        for branch in branches {
            guard let cond = branch.conditionText else { continue }
            guard let ifExpr = parseIfFromConditionAndBody(
                condition: cond,
                bodySource: branch.bodySource
            ) else { continue }
            let bindings = KoControlFlowGuardAnalysis.bindingNames(in: ifExpr.conditions)
            for name in bindings where referencesIdentifier(ifExpr.body.statements, name: name) {
                return true
            }
        }
        return false
    }

    // MARK: - Condition exclusions

    static func conditionsRequireExclusion(_ conditions: ConditionElementListSyntax) -> Bool {
        for element in conditions {
            if element.condition.is(AvailabilityConditionSyntax.self) {
                return true
            }
            if conditionElementHasWeakOrUnownedCapture(element) {
                return true
            }
            if conditionElementIsSelfOptionalBinding(element) {
                return true
            }
            if conditionElementContainsIfDirective(element) {
                return true
            }
        }
        return false
    }

    private static func conditionElementIsSelfOptionalBinding(_ element: ConditionElementSyntax) -> Bool {
        guard let optional = element.condition.as(OptionalBindingConditionSyntax.self),
              optional.bindingSpecifier.tokenKind == .keyword(.let),
              optional.pattern.as(IdentifierPatternSyntax.self)?.identifier.text == "self"
        else {
            return false
        }
        return true
    }

    private static func conditionElementHasWeakOrUnownedCapture(_ element: ConditionElementSyntax) -> Bool {
        // `[weak self]` 等多出现在表达式条件里，AST 形态不统一，子串作补充判断。
        let text = element.trimmedDescription
        return text.contains("[weak ") || text.contains("[unowned ")
    }

    private static func conditionElementContainsIfDirective(_ element: ConditionElementSyntax) -> Bool {
        // `#if` 出现在条件表达式里时 AST 难以完整覆盖，结合子串兜底。
        let text = element.trimmedDescription
        return text.contains("#if ") || text.contains("#elseif")
    }

    // MARK: - Body / statement analysis

    static func referencesIdentifier(_ statements: CodeBlockItemListSyntax, name: String) -> Bool {
        let visitor = IdentifierReferenceVisitor(targetName: name)
        visitor.walk(Syntax(statements))
        return visitor.found
    }

    static func referencesIdentifier(inBodySource source: String, name: String) -> Bool {
        guard let block = parseWrappedBlock(source) else { return false }
        return referencesIdentifier(block, name: name)
    }

    static func hasForbiddenControlFlow(
        _ statements: CodeBlockItemListSyntax,
        allowSingleBreak: Bool = false
    ) -> Bool {
        let visitor = ForbiddenControlFlowVisitor(allowSingleBreak: allowSingleBreak)
        visitor.walk(Syntax(statements))
        return visitor.found
    }

    static func hasForbiddenControlFlow(inBodySource source: String, allowSingleBreak: Bool = false) -> Bool {
        guard let block = parseWrappedBlock(source) else { return false }
        return hasForbiddenControlFlow(block, allowSingleBreak: allowSingleBreak)
    }

    /// 分支 / guard tail 是否含 `return`（switch+default:break 分发时会丢失返回路径）。
    static func statementsContainReturn(_ statements: CodeBlockItemListSyntax) -> Bool {
        let visitor = ReturnStmtVisitor()
        visitor.walk(Syntax(statements))
        return visitor.found
    }

    static func statementsContainReturn(inSource source: String) -> Bool {
        guard let block = parseWrappedBlock(source) else { return false }
        return statementsContainReturn(block)
    }

    /// 分支体是否含 `break` / `continue`（switch 分发时只能跳出 switch，无法跳出外层循环）。
    static func statementsContainLoopControl(_ statements: CodeBlockItemListSyntax) -> Bool {
        let visitor = LoopControlStmtVisitor()
        visitor.walk(Syntax(statements))
        return visitor.found
    }

    static func statementsContainLoopControl(inSource source: String) -> Bool {
        guard let block = parseWrappedBlock(source) else { return false }
        return statementsContainLoopControl(block)
    }

    /// 分支体是否对外层已声明标识符做赋值（`url = …`）。switch+`default: break` 分发时 Swift 无法证明一定初始化。
    static func assignsToOuterIdentifier(inSource source: String) -> Bool {
        guard let block = parseWrappedBlock(source) else { return false }
        let visitor = OuterAssignmentVisitor()
        visitor.walk(Syntax(block))
        return visitor.found
    }

    static func branchesAssignToOuterIdentifier(_ branches: [KoControlFlowBranch]) -> Bool {
        branches.contains { assignsToOuterIdentifier(inSource: $0.bodySource) }
    }

    static func containsKoSplitMarker(_ statements: CodeBlockItemListSyntax) -> Bool {
        // ko-split 标记仅出现在注释/字符串字面量中，用 trivia + 字面量扫描即可。
        let visitor = KoSplitMarkerVisitor()
        visitor.walk(Syntax(statements))
        return visitor.found
    }

    static func containsKoSplitMarker(inBodySource source: String) -> Bool {
        if source.contains("ko-split:") { return true }
        guard let block = parseWrappedBlock(source) else { return false }
        return containsKoSplitMarker(block)
    }

    static func containsDispatchQueueOrTask(_ statements: CodeBlockItemListSyntax) -> Bool {
        let visitor = AsyncDispatchVisitor()
        visitor.walk(Syntax(statements))
        return visitor.found
    }

    static func containsDispatchQueueOrTask(inBodySource source: String) -> Bool {
        guard let block = parseWrappedBlock(source) else {
            return source.contains("DispatchQueue.") || source.contains("Task {")
        }
        return containsDispatchQueueOrTask(block)
    }

    static func isSimpleElseBody(_ source: String) -> Bool {
        guard let block = parseWrappedBlock(source) else { return false }
        let items = Array(block).filter { item in
            !item.trimmedDescription.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        }
        guard items.count == 1 else { return false }
        switch items[0].item {
        case .stmt(let stmt):
            return stmt.is(ReturnStmtSyntax.self)
                || stmt.is(BreakStmtSyntax.self)
                || stmt.is(ContinueStmtSyntax.self)
        default:
            return false
        }
    }

    // MARK: - Switch

    static func switchHasExclusion(_ node: SwitchExprSyntax) -> Bool {
        for element in node.cases {
            if element.is(IfConfigDeclSyntax.self) {
                return true
            }
            guard let switchCase = element.as(SwitchCaseSyntax.self) else { continue }
            if switchCase.attribute != nil {
                return true
            }
            if caseContainsFallthrough(switchCase) {
                return true
            }
            if statementsContainIfConfig(switchCase.statements) {
                return true
            }
        }
        return false
    }

    private static func caseContainsFallthrough(_ switchCase: SwitchCaseSyntax) -> Bool {
        for item in switchCase.statements {
            if case .stmt(let stmt) = item.item, stmt.is(FallThroughStmtSyntax.self) {
                return true
            }
        }
        return false
    }

    static func statementsContainIfConfig(_ statements: CodeBlockItemListSyntax) -> Bool {
        for item in statements {
            if item.item.is(IfConfigDeclSyntax.self) {
                return true
            }
        }
        return false
    }

    // MARK: - FS11 condition split

    static func splitConditionTexts(_ conditions: ConditionElementListSyntax) -> [String] {
        conditions.compactMap { element -> String? in
            let text = element.condition.trimmedDescription
                .trimmingCharacters(in: .whitespacesAndNewlines)
            return text.isEmpty ? nil : text
        }
    }

    static func splitConditionTexts(fromConditionsText text: String) -> [String] {
        guard let list = parseConditionList(text) else { return [] }
        return splitConditionTexts(list)
    }

    /// FS11 按逗号拆条件时，后续条件若引用前面 `let` 绑定名会泄漏作用域。
    static func losesPipeStageBindingScope(_ conditions: ConditionElementListSyntax) -> Bool {
        var boundSoFar: [String] = []
        for element in conditions {
            for name in boundSoFar where conditionElementReferencesIdentifier(element, name: name) {
                return true
            }
            boundSoFar.append(contentsOf: bindingNamesInElement(element))
        }
        return false
    }

    static func losesPipeStageBindingScope(conditionsText: String) -> Bool {
        guard let list = parseConditionList(conditionsText) else { return false }
        return losesPipeStageBindingScope(list)
    }

    private static func bindingNamesInElement(_ element: ConditionElementSyntax) -> [String] {
        guard let binding = element.condition.as(OptionalBindingConditionSyntax.self),
              let pattern = binding.pattern.as(IdentifierPatternSyntax.self)
        else { return [] }
        return [pattern.identifier.text]
    }

    private static func conditionElementReferencesIdentifier(
        _ element: ConditionElementSyntax,
        name: String
    ) -> Bool {
        let visitor = IdentifierReferenceVisitor(targetName: name)
        visitor.walk(Syntax(element))
        return visitor.found
    }

    // MARK: - Flag setter if (idempotency)

    static func isFlagSetterIf(_ node: IfExprSyntax) -> Bool {
        let items = Array(node.body.statements).filter {
            !$0.trimmedDescription.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        }
        guard !items.isEmpty, items.count <= 2 else { return false }
        return items.allSatisfy { item in
            guard case .stmt(let stmt) = item.item,
                  let exprStmt = stmt.as(ExpressionStmtSyntax.self),
                  let assign = exprStmt.expression.as(InfixOperatorExprSyntax.self)
            else { return false }
            guard assign.operator.trimmedDescription == "=" else { return false }
            return assign.leftOperand.trimmedDescription.contains("_cf_")
                || assign.leftOperand.trimmedDescription.contains("_ko_cf_")
        }
    }

    // MARK: - Visitors

    private final class IdentifierReferenceVisitor: SyntaxVisitor {
        private let targetName: String
        private(set) var found = false

        init(targetName: String) {
            self.targetName = targetName
            super.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: DeclReferenceExprSyntax) -> SyntaxVisitorContinueKind {
            if node.baseName.text == targetName {
                found = true
                return .skipChildren
            }
            return .visitChildren
        }
    }

  private final class OuterAssignmentVisitor: SyntaxVisitor {
        private(set) var found = false

        override init(viewMode: SyntaxTreeViewMode) {
            super.init(viewMode: viewMode)
        }

        convenience init() {
            self.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: InfixOperatorExprSyntax) -> SyntaxVisitorContinueKind {
            if node.operator.is(AssignmentExprSyntax.self) {
                recordAssignmentTarget(node.leftOperand)
            }
            return .visitChildren
        }

        override func visit(_ node: SequenceExprSyntax) -> SyntaxVisitorContinueKind {
            let elements = Array(node.elements)
            guard elements.count >= 3 else { return .visitChildren }
            for index in 1..<(elements.count - 1) {
                if elements[index].is(AssignmentExprSyntax.self) {
                    recordAssignmentTarget(elements[index - 1])
                    return .skipChildren
                }
            }
            return .visitChildren
        }

        private func recordAssignmentTarget(_ expr: ExprSyntax) {
            guard let ref = expr.as(DeclReferenceExprSyntax.self) else { return }
            let name = ref.baseName.text
            if !name.hasPrefix("_cf_"), !name.hasPrefix("_ko_cf_") {
                found = true
            }
        }
    }

    private final class ReturnStmtVisitor: SyntaxVisitor {
        private(set) var found = false

        override init(viewMode: SyntaxTreeViewMode) {
            super.init(viewMode: viewMode)
        }

        convenience init() {
            self.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: ReturnStmtSyntax) -> SyntaxVisitorContinueKind {
            found = true
            return .skipChildren
        }
    }

    private final class LoopControlStmtVisitor: SyntaxVisitor {
        private(set) var found = false

        override init(viewMode: SyntaxTreeViewMode) {
            super.init(viewMode: viewMode)
        }

        convenience init() {
            self.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: BreakStmtSyntax) -> SyntaxVisitorContinueKind {
            found = true
            return .skipChildren
        }

        override func visit(_ node: ContinueStmtSyntax) -> SyntaxVisitorContinueKind {
            found = true
            return .skipChildren
        }
    }

    private final class ForbiddenControlFlowVisitor: SyntaxVisitor {
        private let allowSingleBreak: Bool
        private(set) var found = false
        private var breakCount = 0

        init(allowSingleBreak: Bool) {
            self.allowSingleBreak = allowSingleBreak
            super.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: ReturnStmtSyntax) -> SyntaxVisitorContinueKind {
            found = true
            return .skipChildren
        }

        override func visit(_ node: ThrowStmtSyntax) -> SyntaxVisitorContinueKind {
            found = true
            return .skipChildren
        }

        override func visit(_ node: ContinueStmtSyntax) -> SyntaxVisitorContinueKind {
            found = true
            return .skipChildren
        }

        override func visit(_ node: BreakStmtSyntax) -> SyntaxVisitorContinueKind {
            breakCount += 1
            if !(allowSingleBreak && breakCount == 1) {
                found = true
            }
            return .skipChildren
        }

        override func visit(_ node: DeferStmtSyntax) -> SyntaxVisitorContinueKind {
            found = true
            return .skipChildren
        }
    }

    private final class KoSplitMarkerVisitor: SyntaxVisitor {
        private(set) var found = false

        override init(viewMode: SyntaxTreeViewMode) {
            super.init(viewMode: viewMode)
        }

        convenience init() {
            self.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: StringLiteralExprSyntax) -> SyntaxVisitorContinueKind {
            if node.representedLiteralValue?.contains("ko-split:") == true {
                found = true
                return .skipChildren
            }
            return .visitChildren
        }

        override func visit(_ token: TokenSyntax) -> SyntaxVisitorContinueKind {
            if token.leadingTrivia.contains(where: { piece in
                if case .lineComment(let text) = piece { return text.contains("ko-split:") }
                if case .blockComment(let text) = piece { return text.contains("ko-split:") }
                return false
            }) {
                found = true
                return .skipChildren
            }
            return .visitChildren
        }
    }

    private final class AsyncDispatchVisitor: SyntaxVisitor {
        private(set) var found = false

        override init(viewMode: SyntaxTreeViewMode) {
            super.init(viewMode: viewMode)
        }

        convenience init() {
            self.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: DeclReferenceExprSyntax) -> SyntaxVisitorContinueKind {
            let name = node.baseName.text
            if name == "Task" || name == "DispatchQueue" {
                found = true
                return .skipChildren
            }
            return .visitChildren
        }
    }
}
