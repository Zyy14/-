import Foundation
import SwiftSyntax

/// `KoKernel.override init()` 内调用改写（原 `rewriteKernelInitCalls` / `rewriteContainerInitCalls` 文本）。
final class KoRegroupKernelInitCallRewriter: KoSyntaxRewriterBase {
    private let callTargets: [String: String]
    private var insideTargetInit = false
    private let replaceKernelSharedWithSelf: Bool
    private let containerName: String

    init(
        sourceFile: KoSourceFile,
        plan: KoRegroupPlan,
        containerName: String = "KoKernel",
        replaceKernelSharedWithSelf: Bool = true
    ) {
        self.callTargets = Self.buildCallTargets(plan: plan)
        self.containerName = containerName
        self.replaceKernelSharedWithSelf = replaceKernelSharedWithSelf
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: InitializerDeclSyntax) -> DeclSyntax {
        let was = insideTargetInit
        if isTargetInitializer(node) {
            insideTargetInit = true
        }
        let result = super.visit(node)
        insideTargetInit = was
        return result
    }

    override func visit(_ node: MemberAccessExprSyntax) -> ExprSyntax {
        if insideTargetInit, replaceKernelSharedWithSelf,
           node.trimmedDescription.hasPrefix("KoKernel.ko_shared")
        {
            let selfExpr = DeclReferenceExprSyntax(baseName: .identifier("self"))
            if node.declName.baseName.text == "ko_shared" {
                return ExprSyntax(selfExpr)
            }
            return ExprSyntax(
                node.with(
                    \.base,
                    ExprSyntax(
                        MemberAccessExprSyntax(
                            base: ExprSyntax(selfExpr),
                            declName: DeclReferenceExprSyntax(baseName: .identifier("ko_shared"))
                        )
                    )
                )
            )
        }
        return super.visit(node)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        guard insideTargetInit else { return super.visit(node) }
        if let ref = node.calledExpression.as(DeclReferenceExprSyntax.self),
           let replacement = callTargets[ref.baseName.text]
        {
            if let callee = KoRegroupExprParser.parse(replacement) {
                return super.visit(node.with(\.calledExpression, callee))
            }
        }
        return super.visit(node)
    }

    private func isTargetInitializer(_ node: InitializerDeclSyntax) -> Bool {
        if containerName == "KoKernel" {
            return node.modifiers.contains { $0.name.text == "override" }
                && node.signature.parameterClause.parameters.isEmpty
        }
        let sig = node.signature.description
        if sig.contains(": KoKernel") { return true }
        if node.modifiers.contains(where: { $0.name.text == "private" }),
           node.signature.parameterClause.parameters.isEmpty
        {
            return true
        }
        return false
    }

    static func buildCallTargets(plan: KoRegroupPlan) -> [String: String] {
        var map: [String: String] = [:]
        for cls in plan.classes {
            let access: String
            switch cls.form {
            case .instance:
                guard let holder = cls.koKernelHolderName else { continue }
                access = "self.\(holder)"
            case .singleton:
                access = "\(cls.className).\(cls.koSingletonName)"
            case .staticMethods:
                access = cls.className
            }
            for method in cls.methods {
                let name = method.method.name
                if KoRegroupAnchor.kernelBootstrapMethods.contains(name) { continue }
                map[name] = "\(access).\(name)"
            }
        }
        return map
    }
}

enum KoRegroupKernelInitSyntaxRewriter {
    static func rewrite(source: String, plan: KoRegroupPlan, fileName: String = "KoKernel.swift") -> String {
        let file = KoSourceFile(
            url: URL(fileURLWithPath: fileName),
            relativePath: fileName,
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = KoRegroupKernelInitCallRewriter(
            sourceFile: file,
            plan: plan,
            containerName: "KoKernel"
        )
        return rewriter.visit(tree).description
    }

    static func rewriteContainerInit(
        source: String,
        plan: KoRegroupPlan,
        containerName: String
    ) -> String {
        let relevant = plan.classes.filter {
            $0.hostContainer?.className == containerName || (containerName == "KoKernel" && $0.hostContainer == nil)
        }
        guard !relevant.isEmpty else { return source }
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "\(containerName).swift"),
            relativePath: "\(containerName).swift",
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = KoRegroupKernelInitCallRewriter(
            sourceFile: file,
            plan: plan,
            containerName: containerName,
            replaceKernelSharedWithSelf: containerName == "KoKernel"
        )
        return rewriter.visit(tree).description
    }
}
