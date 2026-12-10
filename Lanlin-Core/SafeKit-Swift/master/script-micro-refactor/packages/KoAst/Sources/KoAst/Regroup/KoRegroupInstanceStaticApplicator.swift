import Foundation
import SwiftParser
import SwiftSyntax

enum KoRegroupInstanceStaticApplicator {
    static func apply(
        directory: URL,
        plan: KoRegroupInstanceStaticPlan,
        touchedURLs: inout Set<URL>
    ) throws -> Int {
        guard !plan.entries.isEmpty else { return 0 }
        let byFile = Dictionary(grouping: plan.entries, by: \.fileName)
        var modified = 0

        for (fileName, entries) in byFile.sorted(by: { $0.key < $1.key }) {
            let url = directory.appendingPathComponent(fileName)
            guard FileManager.default.fileExists(atPath: url.path) else { continue }
            let source = try String(contentsOf: url, encoding: .utf8)
            let file = KoSourceFile(url: url, relativePath: fileName, text: source)
            let tree = KoSyntaxParser.parse(file: file)
            let keys = Set(entries.map { KoRegroupInstanceStaticMethodKey(typeName: $0.typeName, methodName: $0.methodName) })
            let rewriter = StaticMethodDeclRewriter(sourceFile: file, picked: keys)
            let rewritten = rewriter.visit(tree)
            guard let sourceFile = rewritten.as(SourceFileSyntax.self) else { continue }
            var updated = sourceFile.description
            updated = KoRegroupStaticSelfBindingRepair.repair(source: updated, relativePath: fileName)
            guard updated != source else { continue }
            try updated.write(to: url, atomically: true, encoding: .utf8)
            touchedURLs.insert(url.standardizedFileURL)
            modified += 1
        }
        return modified
    }
}

struct KoRegroupInstanceStaticMethodKey: Hashable {
    let typeName: String
    let methodName: String
}

private final class StaticMethodDeclRewriter: KoSyntaxRewriterBase {
    private let picked: Set<KoRegroupInstanceStaticMethodKey>
    private var typeStack: [String] = []

    init(sourceFile: KoSourceFile, picked: Set<KoRegroupInstanceStaticMethodKey>) {
        self.picked = picked
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: ClassDeclSyntax) -> DeclSyntax {
        typeStack.append(node.name.text)
        let result = super.visit(node)
        typeStack.removeLast()
        return result
    }

    override func visit(_ node: StructDeclSyntax) -> DeclSyntax {
        typeStack.append(node.name.text)
        let result = super.visit(node)
        typeStack.removeLast()
        return result
    }

    override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
        guard let typeName = typeStack.last else {
            return super.visit(node)
        }
        let key = KoRegroupInstanceStaticMethodKey(typeName: typeName, methodName: node.name.text)
        guard picked.contains(key) else {
            return super.visit(node)
        }
        if node.modifiers.contains(where: { $0.name.text == "static" }) {
            return super.visit(node)
        }
        let staticMod: DeclModifierSyntax
        let funcKeyword: TokenSyntax
        if node.modifiers.isEmpty {
            let indent = node.funcKeyword.leadingTrivia
            staticMod = DeclModifierSyntax(
                name: .keyword(.static, leadingTrivia: indent, trailingTrivia: .space)
            )
            funcKeyword = node.funcKeyword.with(\.leadingTrivia, Trivia())
        } else {
            staticMod = DeclModifierSyntax(
                name: .keyword(.static, trailingTrivia: .space)
            )
            funcKeyword = node.funcKeyword
        }
        let modifiers = DeclModifierListSyntax([staticMod] + Array(node.modifiers))
        let updated = node.with(\.modifiers, modifiers).with(\.funcKeyword, funcKeyword)
        return DeclSyntax(updated)
    }
}
