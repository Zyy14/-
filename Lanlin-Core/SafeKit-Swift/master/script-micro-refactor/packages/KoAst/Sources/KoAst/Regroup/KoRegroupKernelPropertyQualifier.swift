import Foundation
import SwiftParser
import SwiftSyntax

/// regroup 后：KoKernel 外的 `ko_syncLock` / `ko_ctxKey` / `ko_store` / `ko_hostStores` 统一前缀 `KoKernel.ko_shared.`。
enum KoRegroupKernelPropertyQualifier {
    static func qualify(directory: URL) throws -> [String] {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        )
        .filter { url in
            url.pathExtension == "swift"
                && url.lastPathComponent.hasPrefix("KoR")
        }
        .sorted { $0.lastPathComponent < $1.lastPathComponent }

        var modified: [String] = []
        for url in urls {
            let source = try String(contentsOf: url, encoding: .utf8)
            let updated = qualify(source: source)
            guard updated != source else { continue }
            try updated.write(to: url, atomically: true, encoding: .utf8)
            modified.append(url.lastPathComponent)
        }
        return modified
    }

    static func qualify(source: String) -> String {
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoRQualify.swift"),
            relativePath: "KoRQualify.swift",
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = Rewriter(sourceFile: file)
        let rewritten = rewriter.visit(tree)
        guard let sourceFile = rewritten.as(SourceFileSyntax.self) else {
            return source
        }
        return sourceFile.description
    }

    private static let properties = KoRegroupAnchor.kernelPropertyRefs
    private static let sharedRoot: ExprSyntax = {
        KoRegroupExprParser.parse("KoKernel.ko_shared")
            ?? ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier("KoKernel")))
    }()

    private final class Rewriter: KoSyntaxRewriterBase {
        private let properties = KoRegroupAnchor.kernelPropertyRefs

        override func visit(_ node: MemberAccessExprSyntax) -> ExprSyntax {
            let name = node.declName.baseName.text
            guard properties.contains(name), !Self.isSharedKernelAccess(node) else {
                return super.visit(node)
            }
            return super.visit(Self.sharedProperty(name))
        }

        override func visit(_ node: DeclReferenceExprSyntax) -> ExprSyntax {
            let name = node.baseName.text
            guard properties.contains(name), shouldQualify(node) else {
                return super.visit(node)
            }
            return super.visit(Self.sharedProperty(name, trailingTrivia: Self.preservedTrailingTrivia(from: node)))
        }

        private func shouldQualify(_ node: DeclReferenceExprSyntax) -> Bool {
            guard let parent = node.parent else { return false }
            if parent.is(IdentifierPatternSyntax.self) { return false }
            if parent.is(MemberTypeSyntax.self) || parent.is(IdentifierTypeSyntax.self) { return false }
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
            // `ko_ctxKey != nil`：DeclReference 的直接父节点是 ExprListSyntax，再上才是 SequenceExpr
            if parent.is(SequenceExprSyntax.self) || parent.is(ExprListSyntax.self) { return true }
            if parent.is(TernaryExprSyntax.self) { return true }
            if parent.is(InitializerClauseSyntax.self) { return true }
            return false
        }

        /// `ko_ctxKey!= nil` 会被词法分析成强制解包 + 赋值；替换后必须保留/补上空格。
        private static func preservedTrailingTrivia(from node: DeclReferenceExprSyntax) -> Trivia {
            let existing = node.baseName.trailingTrivia
            if existing.contains(where: {
                if case .spaces = $0 { return true }
                if case .tabs = $0 { return true }
                if case .newlines = $0 { return true }
                return false
            }) {
                return existing
            }
            return existing + .space
        }

        private static func sharedProperty(_ name: String, trailingTrivia: Trivia = []) -> ExprSyntax {
            ExprSyntax(
                MemberAccessExprSyntax(
                    base: sharedRoot,
                    declName: DeclReferenceExprSyntax(
                        baseName: .identifier(name, trailingTrivia: trailingTrivia)
                    )
                )
            )
        }

        private static func isSharedKernelAccess(_ node: MemberAccessExprSyntax) -> Bool {
            guard let base = node.base?.as(MemberAccessExprSyntax.self) else { return false }
            return base.declName.baseName.text == "ko_shared"
                && base.base?.as(DeclReferenceExprSyntax.self)?.baseName.text == "KoKernel"
        }
    }
}
