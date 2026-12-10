import Foundation
import SwiftParser
import SwiftSyntax

enum KoRegroupExprParser {
    static func parse(_ text: String) -> ExprSyntax? {
        let parts = text.split(separator: ".").map(String.init)
        guard let first = parts.first else { return nil }
        var expr: ExprSyntax = ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier(first)))
        for part in parts.dropFirst() {
            expr = ExprSyntax(
                MemberAccessExprSyntax(
                    base: expr,
                    declName: DeclReferenceExprSyntax(baseName: .identifier(part))
                )
            )
        }
        return expr
    }
}

final class KoRegroupCallRewriter: KoSyntaxRewriterBase {
    private let routing: [String: KoRegroupMethodRoute]
    private let bodyContext: KoRegroupBodyCallContext?
    private var insideKernelInit = false
    private var currentFunctionName: String?

    init(
        sourceFile: KoSourceFile,
        routing: [String: KoRegroupMethodRoute],
        bodyContext: KoRegroupBodyCallContext? = nil
    ) {
        self.routing = routing
        self.bodyContext = bodyContext
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
        let wasInsideKernelInit = insideKernelInit
        let previousFunction = currentFunctionName
        currentFunctionName = node.name.text
        if sourceFile.relativePath.hasSuffix("KoKernel.swift"),
           node.name.text == "init",
           node.signature.parameterClause.parameters.isEmpty
        {
            insideKernelInit = true
        }
        let result = super.visit(node)
        insideKernelInit = wasInsideKernelInit
        currentFunctionName = previousFunction
        return result
    }

    override func visit(_ node: MacroExpansionExprSyntax) -> ExprSyntax {
        if node.macroName.text == "selector" {
            return ExprSyntax(node)
        }
        return super.visit(node)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        var current = node
        let rewritten = rewriteCallIfNeeded(node)
        if rewritten.description != node.description {
            current = rewritten
        }
        return super.visit(current)
    }

    override func visit(_ node: MemberAccessExprSyntax) -> ExprSyntax {
        if insideKernelInit { return super.visit(node) }
        if node.parent?.is(FunctionCallExprSyntax.self) == true { return super.visit(node) }
        if bodyContext != nil { return super.visit(node) }

        let methodName = node.declName.baseName.text
        guard methodName.hasPrefix("ko_"), !methodName.hasSuffix("Impl"), !methodName.hasPrefix("ko_objc_") else {
            return super.visit(node)
        }
        if let callee = fixMisqualifiedMemberCallee(node) {
            return super.visit(callee)
        }
        return super.visit(node)
    }

    private func rewriteCallIfNeeded(_ node: FunctionCallExprSyntax) -> FunctionCallExprSyntax {
        if insideKernelInit { return node }

        let methodName: String? = {
            if let member = node.calledExpression.as(MemberAccessExprSyntax.self) {
                return member.declName.baseName.text
            }
            if let ref = node.calledExpression.as(DeclReferenceExprSyntax.self) {
                return ref.baseName.text
            }
            return nil
        }()

        if let methodName,
           methodName.hasPrefix("ko_objc_"),
           methodName == currentFunctionName
        {
            return node.with(
                \.calledExpression,
                ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier(methodName)))
            )
        }

        if let member = node.calledExpression.as(MemberAccessExprSyntax.self) {
            let methodName = member.declName.baseName.text
            guard methodName.hasPrefix("ko_"), !methodName.hasSuffix("Impl") else { return node }
            if bodyContext == nil {
                if let callee = fixMisqualifiedMemberCallee(member) {
                    return node.with(\.calledExpression, callee)
                }
                return node
            }
            if let prefix = resolveCalleePrefix(for: methodName),
               shouldRewriteMemberBase(member.base, targetPrefix: prefix)
            {
                let newCallee = parseCallee(method: methodName, prefix: prefix)
                var updated = node.with(\.calledExpression, newCallee)
                if let route = routing[methodName] {
                    updated = injectSyntheticArgsIfNeeded(updated, route: route)
                }
                return updated
            }
        }

        if let ref = node.calledExpression.as(DeclReferenceExprSyntax.self) {
            let methodName = ref.baseName.text
            guard methodName.hasPrefix("ko_"), !methodName.hasSuffix("Impl") else { return node }
            if bodyContext == nil, methodName.hasPrefix("ko_objc_") { return node }
            if let prefix = resolveCalleePrefix(for: methodName) {
                var updated = node.with(\.calledExpression, parseCallee(method: methodName, prefix: prefix))
                if let route = routing[methodName] {
                    updated = injectSyntheticArgsIfNeeded(updated, route: route)
                }
                return updated
            }
        }

        return node
    }

    /// 文件级：前缀与 routing 不一致时整段替换（依赖 ko_* 全局唯一）。
    private func misqualifiedCallee(_ member: MemberAccessExprSyntax, route: KoRegroupMethodRoute) -> ExprSyntax? {
        let methodName = member.declName.baseName.text
        let target = route.accessPath
        guard let base = member.base else {
            return parseCallee(method: methodName, prefix: target)
        }
        let prefix = base.trimmedDescription
        if prefix == target { return nil }
        if route.form == .singleton, prefix == route.className, target.hasPrefix(prefix + ".") {
            return parseCallee(method: methodName, prefix: target)
        }
        if isLocalHolderCallee(prefix: prefix, targetAccessPath: target, route: route) { return nil }
        return parseCallee(method: methodName, prefix: target)
    }

    /// Layer-2 host 容器内：`ko_152_2.ko_method` / `self.ko_152_2.ko_method` 已是正确局部路径，勿扩成 `KoKernel.ko_shared.*`。
    private func isLocalHolderCallee(prefix: String, targetAccessPath: String, route: KoRegroupMethodRoute) -> Bool {
        if targetAccessPath.hasSuffix(".\(prefix)") { return true }
        if prefix.hasPrefix("self."), targetAccessPath.hasSuffix(".\(String(prefix.dropFirst(5)))") { return true }
        if prefix.hasPrefix("self?."), targetAccessPath.hasSuffix(".\(String(prefix.dropFirst(6)))") { return true }
        let holderName = KoRegroupHolderAccess.holderPropertyName(forClassName: route.className)
        if targetAccessPath == route.className {
            if prefix == holderName { return true }
            if prefix == "self.\(holderName)" || prefix == "self?.\(holderName)" { return true }
        }
        return false
    }

    private func fixMisqualifiedMemberCallee(_ member: MemberAccessExprSyntax) -> ExprSyntax? {
        let methodName = member.declName.baseName.text
        guard methodName.hasPrefix("ko_"), !methodName.hasSuffix("Impl"),
              !methodName.hasPrefix("ko_objc_"),
              let route = routing[methodName]
        else { return nil }
        return misqualifiedCallee(member, route: route)
    }

    private func resolveCalleePrefix(for method: String) -> String? {
        if let bodyContext {
            if let prefix = bodyContext.calleePrefix(for: method) { return prefix }
            return bodyContext.bareAnchorCalleePrefix(for: method)
        }
        guard let route = routing[method] else { return nil }
        return route.accessPath
    }

    private func parseCallee(method: String, prefix: String) -> ExprSyntax {
        if let base = KoRegroupExprParser.parse(prefix) {
            return ExprSyntax(
                MemberAccessExprSyntax(
                    base: base,
                    declName: DeclReferenceExprSyntax(baseName: .identifier(method))
                )
            )
        }
        return ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier(method)))
    }

    private func shouldRewriteMemberBase(_ base: ExprSyntax?, targetPrefix: String) -> Bool {
        guard let base else { return true }
        let baseText = base.trimmedDescription
        if baseText == targetPrefix { return false }
        // 文件级 sync：保留同类 self 调用；只修 stale / 错误前缀。
        if bodyContext == nil, isSelfReceiver(base) { return false }
        if targetPrefix.hasPrefix(baseText + ".") { return true }
        if isSelfReceiver(base) { return true }
        return true
    }

    private func isSelfReceiver(_ expr: ExprSyntax) -> Bool {
        var current: ExprSyntax? = expr
        while let optional = current?.as(OptionalChainingExprSyntax.self) {
            current = optional.expression
        }
        return current?.as(DeclReferenceExprSyntax.self)?.baseName.text == "self"
    }

    private func injectSyntheticArgsIfNeeded(_ node: FunctionCallExprSyntax, route: KoRegroupMethodRoute) -> FunctionCallExprSyntax {
        // 合成参数由 public 包装方法承担；params 已 sync 的调用点 regroup 末尾会再跑 KoCallSiteSyncPass（新生成/搬迁代码）。
        _ = route
        return node
    }

}

enum KoRegroupBodySyntaxRewriter {
    /// 将搬迁的方法体按 AST 改写 `ko_*` 调用（替代文本 `replaceSelfCalls` / `replaceBareCalls`）。
    static func rewriteCalls(body: String, context: KoRegroupBodyCallContext) -> String {
        let trimmed = body.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return trimmed }
        let wrapped = "func _ko_regroup_body() {\n\(trimmed)\n}"
        let file = KoSourceFile(url: URL(fileURLWithPath: "KoRegroupBody.swift"), relativePath: "KoRegroupBody.swift", text: wrapped)
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = KoRegroupCallRewriter(
            sourceFile: file,
            routing: context.routing,
            bodyContext: context
        )
        let rewritten = rewriter.visit(tree)
        guard let funcDecl = rewritten.statements.first?.item.as(FunctionDeclSyntax.self),
              let code = funcDecl.body
        else {
            return trimmed
        }
        return KoRegroupSyntaxEmitter.emitCodeBlockBody(code)
    }
}

final class KoRegroupRemovalRewriter: KoSyntaxRewriterBase {
    private let movedMethodNames: Set<String>
    private let movedProtocolKeys: Set<String>

    init(sourceFile: KoSourceFile, movedMethodNames: Set<String>, movedProtocolKeys: Set<String>) {
        self.movedMethodNames = movedMethodNames
        self.movedProtocolKeys = movedProtocolKeys
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: SourceFileSyntax) -> SourceFileSyntax {
        var filteredMembers: [CodeBlockItemSyntax] = []
        for statement in node.statements {
            if let ext = statement.item.as(ExtensionDeclSyntax.self) {
                let protocols = ext.inheritanceClause?.inheritedTypes.map { $0.type.trimmedDescription } ?? []
                if !protocols.isEmpty, protocols.allSatisfy({ movedProtocolKeys.contains($0) }) {
                    continue
                }
                filteredMembers.append(statement)
            } else {
                filteredMembers.append(statement)
            }
        }
        let updated = node.with(\.statements, CodeBlockItemListSyntax(filteredMembers))
        return super.visit(updated)
    }

    override func visit(_ node: MemberBlockSyntax) -> MemberBlockSyntax {
        let filtered = node.members.filter { item in
            guard let funcDecl = item.decl.as(FunctionDeclSyntax.self) else { return true }
            return !movedMethodNames.contains(funcDecl.name.text)
        }
        return super.visit(node.with(\.members, filtered))
    }
}

final class KoRegroupDelegateAssignRewriter: KoSyntaxRewriterBase {
    private let delegateByProtocol: [String: String]
    private let methodRouting: [String: KoRegroupMethodRoute]
    private let callSiteCatalog: KoCallSitePlanCatalog

    init(
        sourceFile: KoSourceFile,
        delegateByProtocol: [String: String],
        methodRouting: [String: KoRegroupMethodRoute] = [:],
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) {
        self.delegateByProtocol = delegateByProtocol
        self.methodRouting = methodRouting
        self.callSiteCatalog = callSiteCatalog
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: InfixOperatorExprSyntax) -> ExprSyntax {
        if let rewritten = KoRegroupDelegateSyntaxRules.rewriteAssignment(
            node,
            delegateByProtocol: delegateByProtocol,
            sourceText: sourceFile.text
        ) {
            return super.visit(rewritten)
        }
        return super.visit(node)
    }

    override func visit(_ node: SequenceExprSyntax) -> ExprSyntax {
        if let rewritten = KoRegroupDelegateSyntaxRules.rewriteSequenceAssignment(
            node,
            delegateByProtocol: delegateByProtocol,
            sourceText: sourceFile.text
        ) {
            return super.visit(rewritten)
        }
        return super.visit(node)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        if let rewritten = KoRegroupDelegateSyntaxRules.rewriteObserverCalls(
            node,
            delegateByProtocol: delegateByProtocol,
            methodRouting: methodRouting,
            callSiteCatalog: callSiteCatalog
        ) {
            return ExprSyntax(rewritten)
        }
        return super.visit(node)
    }
}
