import Foundation
import SwiftParser
import SwiftSyntax

/// 搬迁方法体内 `self` 上的 kernel 属性 / sync-cluster 调用 → host kernel 属性或 `KoKernel.ko_shared`（AST，替代文本 `rewriteKernelStorageReferences`）。
enum KoRegroupKernelStorageSyntaxRewriter {
    static func rewrite(body: String, classPlan: KoRegroupClassPlan? = nil) -> String {
        let trimmed = body.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return trimmed }
        let wrapped = "func _ko_regroup_body() {\n\(trimmed)\n}"
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoRegroupBody.swift"),
            relativePath: "KoRegroupBody.swift",
            text: wrapped
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = KoRegroupKernelStorageRewriter(sourceFile: file, classPlan: classPlan)
        let rewritten = rewriter.visit(tree)
        guard let funcDecl = rewritten.statements.first?.item.as(FunctionDeclSyntax.self),
              let code = funcDecl.body
        else {
            return trimmed
        }
        return KoRegroupSyntaxEmitter.emitCodeBlockBody(code)
    }
}

final class KoRegroupKernelStorageRewriter: KoSyntaxRewriterBase {
    private let kernelProperties = KoRegroupAnchor.kernelPropertyRefs
    private let coreMethods = KoRegroupSyncCluster.coreMethodNames
    private let classPlan: KoRegroupClassPlan?
    private let kernelRoot: ExprSyntax
    private var selfAliases: Set<String> = []
    private var hostTupleAliases: Set<String> = []
    private var localClosureKernelParameterIndices: [String: Set<Int>] = [:]

    init(sourceFile: KoSourceFile, classPlan: KoRegroupClassPlan? = nil) {
        self.classPlan = classPlan
        self.kernelRoot = KoRegroupExprParser.parse("KoKernel.ko_shared")
            ?? ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier("KoKernel")))
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
        let saved = selfAliases
        let savedHost = hostTupleAliases
        let savedClosureParams = localClosureKernelParameterIndices
        selfAliases = Self.collectSelfAliases(in: node.body)
        hostTupleAliases = Self.collectHostTupleElementAliases(in: node.body)
        localClosureKernelParameterIndices = KoRegroupLocalClosureParameterIndex.build(in: node.body)
        defer {
            selfAliases = saved
            hostTupleAliases = savedHost
            localClosureKernelParameterIndices = savedClosureParams
        }
        return super.visit(node)
    }

    override func visit(_ node: OptionalChainingExprSyntax) -> ExprSyntax {
        if let member = node.expression.as(MemberAccessExprSyntax.self),
           kernelProperties.contains(member.declName.baseName.text),
           isSelfReceiver(member.base)
        {
            return kernelMemberExpr(property: member.declName.baseName.text)
        }
        return super.visit(node)
    }

    override func visit(_ node: MemberAccessExprSyntax) -> ExprSyntax {
        if let classPlan,
           let hostKernelProperty = classPlan.hostContainer?.kernelPropertyName,
           node.declName.baseName.text == hostKernelProperty,
           let base = node.base,
           isSelfValue(ExprSyntax(base))
        {
            return super.visit(
                kernelStorageBase(preservingUnwrapFrom: ExprSyntax(base))
            )
        }
        if let classPlan,
           classPlan.form != .staticMethods,
           let baseRef = node.base?.as(DeclReferenceExprSyntax.self),
           selfAliases.contains(baseRef.baseName.text),
           kernelProperties.contains(node.declName.baseName.text)
        {
            return kernelMemberExpr(property: node.declName.baseName.text)
        }
        if let baseRef = node.base?.as(DeclReferenceExprSyntax.self),
           kernelProperties.contains(baseRef.baseName.text)
        {
            return super.visit(
                ExprSyntax(node.with(\.base, kernelMemberExpr(property: baseRef.baseName.text)))
            )
        }
        let property = node.declName.baseName.text
        guard kernelProperties.contains(property) else {
            return super.visit(node)
        }
        if isSelfReceiver(node.base) || node.base == nil {
            return kernelMemberExpr(property: property)
        }
        if let classPlan,
           classPlan.form != .staticMethods,
           let baseRef = node.base?.as(DeclReferenceExprSyntax.self),
           selfAliases.contains(baseRef.baseName.text)
        {
            return kernelMemberExpr(property: property)
        }
        if let baseRef = node.base?.as(DeclReferenceExprSyntax.self),
           baseRef.baseName.text == property
        {
            return kernelMemberExpr(property: property)
        }
        return super.visit(node)
    }

    override func visit(_ node: DeclReferenceExprSyntax) -> ExprSyntax {
        let name = node.baseName.text
        guard kernelProperties.contains(name), shouldQualifyBareProperty(node) else {
            return super.visit(node)
        }
        return kernelMemberExpr(property: name)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        if let localName = node.calledExpression.as(DeclReferenceExprSyntax.self)?.baseName.text,
           let kernelIndices = localClosureKernelParameterIndices[localName],
           !kernelIndices.isEmpty
        {
            var items = Array(node.arguments)
            var changed = false
            for index in kernelIndices where items.indices.contains(index) {
                let expression = ExprSyntax(items[index].expression)
                guard isSelfValue(expression) else { continue }
                items[index] = items[index].with(
                    \.expression,
                    kernelStorageBase(preservingUnwrapFrom: expression)
                )
                changed = true
            }
            if changed {
                return super.visit(node.with(\.arguments, LabeledExprListSyntax(items)))
            }
        }

        guard let methodName = KoParamCallMatcher.methodName(from: node.calledExpression),
              coreMethods.contains(methodName),
              !node.arguments.isEmpty,
              isKernelStorageHostArgument(ExprSyntax(node.arguments.first!.expression))
        else {
            return super.visit(node)
        }
        var items = Array(node.arguments)
        items[0] = items[0].with(\.expression, kernelStorageBase())
        return super.visit(node.with(\.arguments, LabeledExprListSyntax(items)))
    }

    // MARK: - Helpers

    private func kernelMemberExpr(property: String) -> ExprSyntax {
        return ExprSyntax(
            MemberAccessExprSyntax(
                base: kernelRoot,
                declName: DeclReferenceExprSyntax(baseName: .identifier(property))
            )
        )
    }

    private func kernelStorageBase() -> ExprSyntax {
        if let classPlan,
           classPlan.form != .staticMethods,
           let base = KoRegroupExprParser.parse("self.\(classPlan.koKernelPropertyName)")
        {
            return base
        }
        return kernelRoot
    }

    private func kernelStorageBase(preservingUnwrapFrom expression: ExprSyntax) -> ExprSyntax {
        guard let classPlan, classPlan.form != .staticMethods else {
            return kernelRoot
        }
        let selfBase = expression.as(ForceUnwrapExprSyntax.self) == nil ? "self" : "self!"
        return KoRegroupExprParser.parse("\(selfBase).\(classPlan.koKernelPropertyName)")
            ?? kernelStorageBase()
    }

    private func isSelfValue(_ expression: ExprSyntax) -> Bool {
        if isSelfReceiver(expression) { return true }
        if let force = expression.as(ForceUnwrapExprSyntax.self) {
            return isSelfReceiver(ExprSyntax(force.expression))
        }
        return false
    }

    private func shouldQualifyBareProperty(_ node: DeclReferenceExprSyntax) -> Bool {
        guard let parent = node.parent else { return false }
        if parent.is(MemberAccessExprSyntax.self) {
            if let member = parent.as(MemberAccessExprSyntax.self),
               member.base?.as(DeclReferenceExprSyntax.self)?.id == node.id
            {
                return false
            }
        }
        if parent.is(LabeledExprSyntax.self) { return true }
        if parent.is(TupleExprSyntax.self) { return true }
        if parent.is(FunctionCallExprSyntax.self) { return true }
        if parent.is(InfixOperatorExprSyntax.self) { return true }
        if isInitializerValueContext(node) { return true }
        return false
    }

    private func isInitializerValueContext(_ node: DeclReferenceExprSyntax) -> Bool {
        var current: Syntax? = Syntax(node)
        while let parent = current?.parent {
            if parent.is(InitializerClauseSyntax.self) { return true }
            if parent.is(FunctionDeclSyntax.self) || parent.is(ClosureExprSyntax.self) { return false }
            current = parent
        }
        return false
    }

    private func isSelfReceiver(_ expr: ExprSyntax?) -> Bool {
        guard let expr else { return false }
        var current: ExprSyntax? = expr
        while let optional = current?.as(OptionalChainingExprSyntax.self) {
            current = optional.expression
        }
        if let inoutExpr = current?.as(InOutExprSyntax.self) {
            current = inoutExpr.expression
        }
        return current?.as(DeclReferenceExprSyntax.self)?.baseName.text == "self"
    }

    /// `let kernel = self` 后 `ko_setHost(kernel, …)` 的首参也应路由到 `ko_base`。
    /// `let lookup = (self, key)` / `for entry in writes` 经 `.0` 间接传 host 时同理。
    private func isKernelStorageHostArgument(_ expr: ExprSyntax) -> Bool {
        if isSelfReceiver(expr) { return true }
        var current: ExprSyntax? = expr
        while let optional = current?.as(OptionalChainingExprSyntax.self) {
            current = optional.expression
        }
        if let member = current?.as(MemberAccessExprSyntax.self),
           member.declName.baseName.text == "0",
           let baseName = member.base?.as(DeclReferenceExprSyntax.self)?.baseName.text,
           hostTupleAliases.contains(baseName)
        {
            return true
        }
        if let name = current?.as(DeclReferenceExprSyntax.self)?.baseName.text {
            return selfAliases.contains(name) || hostTupleAliases.contains(name)
        }
        return false
    }

    private static func collectSelfAliases(in body: CodeBlockSyntax?) -> Set<String> {
        guard let body else { return [] }
        var names: Set<String> = []
        for item in body.statements {
            guard let varDecl = item.item.as(VariableDeclSyntax.self) else { continue }
            for binding in varDecl.bindings {
                guard let initExpr = binding.initializer?.value else { continue }
                guard isSelfInitializer(ExprSyntax(initExpr)) else { continue }
                if let pattern = binding.pattern.as(IdentifierPatternSyntax.self) {
                    names.insert(pattern.identifier.text)
                }
            }
        }
        return names
    }

    private static func isSelfInitializer(_ expr: ExprSyntax) -> Bool {
        isSelfOrCastSelf(expr)
    }

    private static func isSelfOrCastSelf(_ expr: ExprSyntax) -> Bool {
        let trimmed = expr.trimmedDescription
        if trimmed == "self" || trimmed.hasPrefix("self as ") {
            return true
        }
        var current: ExprSyntax? = expr
        while let optional = current?.as(OptionalChainingExprSyntax.self) {
            current = optional.expression
        }
        while let cast = current?.as(AsExprSyntax.self) {
            current = cast.expression
        }
        return current?.as(DeclReferenceExprSyntax.self)?.baseName.text == "self"
    }

    /// `(self, key)` / `[(self, key, value)]` 等混淆后 `.0` 仍表示 global KV host。
    private static func collectHostTupleElementAliases(in body: CodeBlockSyntax?) -> Set<String> {
        guard let body else { return [] }
        var names: Set<String> = []
        for item in body.statements {
            collectHostTupleAliases(from: item, into: &names)
        }
        return names
    }

    private static func collectHostTupleAliases(from item: CodeBlockItemSyntax, into names: inout Set<String>) {
        if let varDecl = item.item.as(VariableDeclSyntax.self) {
            for binding in varDecl.bindings {
                guard let id = binding.pattern.as(IdentifierPatternSyntax.self)?.identifier.text,
                      let initExpr = binding.initializer?.value
                else { continue }
                if isSelfHostTupleExpr(ExprSyntax(initExpr)) || isSelfHostTupleArray(ExprSyntax(initExpr)) {
                    names.insert(id)
                }
            }
        }
        if let forStmt = item.item.as(ForStmtSyntax.self) {
            if let seqName = sequenceDeclRef(forStmt.sequence),
               names.contains(seqName),
               let loopVar = forStmt.pattern.as(IdentifierPatternSyntax.self)?.identifier.text
            {
                names.insert(loopVar)
            }
            for inner in forStmt.body.statements {
                collectHostTupleAliases(from: inner, into: &names)
            }
        }
    }

    private static func sequenceDeclRef(_ expr: ExprSyntax) -> String? {
        expr.as(DeclReferenceExprSyntax.self)?.baseName.text
    }

    private static func isSelfHostTupleExpr(_ expr: ExprSyntax) -> Bool {
        guard let tuple = expr.as(TupleExprSyntax.self),
              let first = tuple.elements.first
        else { return false }
        return isSelfOrCastSelf(ExprSyntax(first.expression))
    }

    private static func isSelfHostTupleArray(_ expr: ExprSyntax) -> Bool {
        guard let array = expr.as(ArrayExprSyntax.self),
              let first = array.elements.first
        else { return false }
        return isSelfHostTupleExpr(ExprSyntax(first.expression))
    }
}

private enum KoRegroupLocalClosureParameterIndex {
    static func build(in body: CodeBlockSyntax?) -> [String: Set<Int>] {
        guard let body else { return [:] }
        let collector = Collector(viewMode: .sourceAccurate)
        collector.walk(Syntax(body))
        return collector.kernelParameterIndices
    }

    private final class Collector: SyntaxVisitor {
        var kernelParameterIndices: [String: Set<Int>] = [:]

        override func visit(_ node: VariableDeclSyntax) -> SyntaxVisitorContinueKind {
            for binding in node.bindings {
                guard let name = binding.pattern.as(IdentifierPatternSyntax.self)?.identifier.text,
                      let closure = binding.initializer?.value.as(ClosureExprSyntax.self),
                      let parameterClause = closure.signature?.parameterClause?
                          .as(ClosureParameterClauseSyntax.self)
                else { continue }

                let indices = Set(
                    parameterClause.parameters.enumerated().compactMap { index, parameter in
                        parameter.type?.trimmedDescription == "KoKernel" ? index : nil
                    }
                )
                if !indices.isEmpty {
                    kernelParameterIndices[name, default: []].formUnion(indices)
                }
            }
            return .visitChildren
        }
    }
}
