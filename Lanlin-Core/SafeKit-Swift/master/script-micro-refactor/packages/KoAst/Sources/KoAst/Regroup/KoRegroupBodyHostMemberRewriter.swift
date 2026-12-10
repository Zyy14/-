import Foundation
import SwiftSyntax

/// 搬迁方法体内 host / kernel 属性成员访问 AST 化（替代 normalizeHost* / replaceBareKernelPropertyRefs 文本）。
final class KoRegroupBodyHostMemberRewriter: KoSyntaxRewriterBase {
    private let classPlan: KoRegroupClassPlan
    private let hostPool: Set<String>
    private let targetProperty: String
    private let staticHostAccess: String?

    init(sourceFile: KoSourceFile, classPlan: KoRegroupClassPlan) {
        self.classPlan = classPlan
        self.hostPool = Self.defaultHostPool
        self.targetProperty = classPlan.koKernelPropertyName
        if classPlan.form == .staticMethods, let host = classPlan.hostContainer {
            self.staticHostAccess = Self.staticHostAccess(for: host, classPlan: classPlan)
        } else {
            self.staticHostAccess = nil
        }
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: MemberAccessExprSyntax) -> ExprSyntax {
        if let inner = node.base?.as(MemberAccessExprSyntax.self),
           hostMemberName(inner) != nil,
           let replacement = rewriteHostBase(inner)
        {
            return super.visit(ExprSyntax(node.with(\.base, replacement)))
        }

        if isSelfReceiver(node.base),
           let replacement = rewriteSelfHostMember(node)
        {
            return super.visit(replacement)
        }

        if let ref = node.base?.as(DeclReferenceExprSyntax.self)?.baseName.text {
            if classPlan.form != .staticMethods, ref == targetProperty {
                let selfExpr = DeclReferenceExprSyntax(baseName: .identifier("self"))
                return super.visit(ExprSyntax(node.with(\.base, ExprSyntax(selfExpr))))
            }
            if let rewritten = rewriteBareHostReference(name: ref) {
                return super.visit(ExprSyntax(node.with(\.base, rewritten)))
            }
        }

        return super.visit(node)
    }

    override func visit(_ node: DeclReferenceExprSyntax) -> ExprSyntax {
        if let rewritten = rewriteBareHostReference(name: node.baseName.text),
           shouldQualifyBareHostRef(node)
        {
            return ExprSyntax(rewritten)
        }
        return super.visit(node)
    }

    // MARK: - Host pool

    private static let defaultHostPool: Set<String> = [
        "ko_host", "ko_ctx", "ko_core", "ko_root", "ko_base", "ko_link", "ko_ref", "ko_node", "ko_hub", "ko_bridge",
    ]

    private func hostMemberName(_ member: MemberAccessExprSyntax) -> String? {
        let name = member.declName.baseName.text
        if hostPool.contains(name) { return name }
        if name.hasPrefix("ko_host"), name.count > 6, name.dropFirst(6).allSatisfy(\.isNumber) { return name }
        return nil
    }

    private func shouldRetarget(_ name: String) -> Bool {
        if classPlan.form == .staticMethods { return true }
        return name != targetProperty
    }

    private func rewriteSelfHostMember(_ node: MemberAccessExprSyntax) -> ExprSyntax? {
        guard let name = hostMemberName(node), shouldRetarget(name) else { return nil }
        return ExprSyntax(
            MemberAccessExprSyntax(
                base: ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier("self"))),
                declName: DeclReferenceExprSyntax(baseName: .identifier(targetProperty))
            )
        )
    }

    private func rewriteHostBase(_ inner: MemberAccessExprSyntax) -> ExprSyntax? {
        guard let name = hostMemberName(inner), shouldRetarget(name) else { return nil }
        guard isSelfReceiver(inner.base) else { return nil }
        if classPlan.form == .staticMethods {
            return KoRegroupExprParser.parse(staticHostAccess ?? "KoKernel.ko_shared")
        }
        return ExprSyntax(
            MemberAccessExprSyntax(
                base: ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier("self"))),
                declName: DeclReferenceExprSyntax(baseName: .identifier(targetProperty))
            )
        )
    }

    private func rewriteBareHostReference(name: String) -> ExprSyntax? {
        guard hostPool.contains(name) || (name.hasPrefix("ko_host") && shouldRetarget(name)) else { return nil }
        if classPlan.form == .staticMethods {
            return KoRegroupExprParser.parse(staticHostAccess ?? "KoKernel.ko_shared")
        }
        return ExprSyntax(
            MemberAccessExprSyntax(
                base: ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier("self"))),
                declName: DeclReferenceExprSyntax(baseName: .identifier(targetProperty))
            )
        )
    }

    private func shouldQualifyBareHostRef(_ node: DeclReferenceExprSyntax) -> Bool {
        guard let parent = node.parent else { return false }
        if parent.is(MemberAccessExprSyntax.self) {
            if let member = parent.as(MemberAccessExprSyntax.self), member.base?.as(DeclReferenceExprSyntax.self)?.id == node.id {
                return true
            }
        }
        return false
    }

    private func isSelfReceiver(_ expr: ExprSyntax?) -> Bool {
        guard let expr else { return false }
        var current: ExprSyntax? = expr
        while let optional = current?.as(OptionalChainingExprSyntax.self) {
            current = optional.expression
        }
        return current?.as(DeclReferenceExprSyntax.self)?.baseName.text == "self"
    }

    private static func staticHostAccess(for host: KoRegroupHostContext, classPlan: KoRegroupClassPlan) -> String {
        KoRegroupHolderAccess.staticHostAccess(for: host, kernelProperty: classPlan.koKernelPropertyName)
    }
}
