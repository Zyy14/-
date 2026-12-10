import Foundation
import SwiftSyntax

/// P2：layer2 host 类型 facade 转发方法插入 / 更新（AST）。
enum KoRegroupHostFacadeSyntaxPatcher {
    static func patch(source: String, patch: KoRegroupHostFacadePatch) -> String {
        guard !patch.methods.isEmpty else { return source }
        guard KoRegroupHostFacadePatcher.hasPrimaryType(source: source, typeName: patch.hostClassName) else {
            return source
        }

        let file = KoSourceFile(
            url: URL(fileURLWithPath: patch.fileName),
            relativePath: patch.fileName,
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = FacadeRewriter(sourceFile: file, patch: patch)
        let rewritten = rewriter.visit(tree)
        guard let sourceFile = rewritten.as(SourceFileSyntax.self) else { return source }
        var text = KoRegroupSyntaxEmitter.emitSourceFile(sourceFile)
        text = KoRegroupNestedWrapperFixer.repair(text)
        text = KoRegroupFacadeForwardFixer.repair(text)
        return text
    }

    private final class FacadeRewriter: KoSyntaxRewriterBase {
        private let patch: KoRegroupHostFacadePatch

        init(sourceFile: KoSourceFile, patch: KoRegroupHostFacadePatch) {
            self.patch = patch
            super.init(sourceFile: sourceFile)
        }

        override func visit(_ node: ClassDeclSyntax) -> DeclSyntax {
            guard node.name.text == patch.hostClassName else { return super.visit(node) }
            return DeclSyntax(applyFacade(to: node.memberBlock).map { node.with(\.memberBlock, $0) } ?? node)
        }

        override func visit(_ node: StructDeclSyntax) -> DeclSyntax {
            guard node.name.text == patch.hostClassName else { return super.visit(node) }
            return DeclSyntax(applyFacade(to: node.memberBlock).map { node.with(\.memberBlock, $0) } ?? node)
        }

        override func visit(_ node: EnumDeclSyntax) -> DeclSyntax {
            guard node.name.text == patch.hostClassName else { return super.visit(node) }
            return DeclSyntax(applyFacade(to: node.memberBlock).map { node.with(\.memberBlock, $0) } ?? node)
        }

        private func applyFacade(to memberBlock: MemberBlockSyntax) -> MemberBlockSyntax? {
            var members = Array(memberBlock.members)
            var changed = false

            for method in patch.methods {
                let holderCall = KoRegroupHostFacadePatcher.holderCallExpressionPublic(for: method)
                let bodyLine = "\(method.returnPrefix)\(holderCall)"
                if let idx = members.firstIndex(where: { matchesFacade($0, signature: method.signature, isStatic: method.isStatic) }),
                   let parsed = KoRegroupSyntaxDeclParser.parseFunctionDecl(
                       signature: method.signature,
                       bodyLines: [bodyLine],
                       staticKeyword: method.isStatic,
                       availabilityAttributes: method.availabilityAttributes
                   )
                {
                    members[idx] = MemberBlockItemSyntax(decl: DeclSyntax(parsed))
                    changed = true
                } else if let parsed = KoRegroupSyntaxDeclParser.parseFunctionDecl(
                    signature: method.signature,
                    bodyLines: [bodyLine],
                    staticKeyword: method.isStatic,
                    availabilityAttributes: method.availabilityAttributes
                ) {
                    members.append(MemberBlockItemSyntax(decl: DeclSyntax(parsed)))
                    changed = true
                }
            }

            return changed ? memberBlock.with(\.members, MemberBlockItemListSyntax(members)) : nil
        }

        private func matchesFacade(_ item: MemberBlockItemSyntax, signature: String, isStatic: Bool) -> Bool {
            guard let funcDecl = item.decl.as(FunctionDeclSyntax.self) else { return false }
            let hasStatic = funcDecl.modifiers.contains { $0.name.text == "static" }
            guard hasStatic == isStatic else { return false }
            let desc = funcDecl.trimmedDescription.replacingOccurrences(of: " ", with: "")
            let marker = "func\(signature)".replacingOccurrences(of: " ", with: "")
            return desc.contains(marker)
        }
    }
}
