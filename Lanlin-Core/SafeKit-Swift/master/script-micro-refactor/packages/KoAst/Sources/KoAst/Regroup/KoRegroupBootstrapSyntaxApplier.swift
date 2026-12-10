import Foundation
import SwiftSyntax

enum KoRegroupBootstrapSyntaxApplier {
    static func apply(source: String, routing: [String: KoRegroupMethodRoute]) -> String {
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoKernel.swift"),
            relativePath: "KoKernel.swift",
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = BootstrapRewriter(routing: routing)
        return rewriter.visit(tree).description
    }

    private final class BootstrapRewriter: KoSyntaxRewriterBase {
        private let routing: [String: KoRegroupMethodRoute]

        init(routing: [String: KoRegroupMethodRoute]) {
            self.routing = routing
            super.init(sourceFile: KoSourceFile(url: URL(fileURLWithPath: "x.swift"), relativePath: "x.swift", text: ""))
        }

        override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
            guard node.name.text == "ko_loginRootViewControllerImpl",
                  var body = node.body
            else { return super.visit(node) }

            let bodyText = body.description
            var prepend: [CodeBlockItemSyntax] = []
            for method in KoRegroupAnchor.kernelBootstrapMethods.sorted() {
                guard !bodyText.contains("\(method)(") else { continue }
                let line = KoRegroupKernelPatcher.bootstrapCallLine(method: method, routing: routing)
                guard let item = KoRegroupSyntaxDeclParser.parseStatement(line) else { continue }
                prepend.append(item)
            }
            guard !prepend.isEmpty else { return super.visit(node) }

            var statements = Array(body.statements)
            statements.insert(contentsOf: prepend, at: 0)
            body = body.with(\.statements, CodeBlockItemListSyntax(statements))
            return super.visit(node.with(\.body, body))
        }
    }
}

enum KoRegroupKernelBootstrapStripRewriter {
    static func strip(from source: String) -> String {
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoKernel.swift"),
            relativePath: "KoKernel.swift",
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = StripRewriter(sourceFile: file)
        return rewriter.visit(tree).description
    }

    private final class StripRewriter: KoSyntaxRewriterBase {
        override func visit(_ node: InitializerDeclSyntax) -> DeclSyntax {
            guard isKernelOverrideInit(node), var body = node.body else {
                return super.visit(node)
            }
            let filtered = body.statements.filter { item in
                !isBootstrapCall(item)
            }
            if filtered.count == body.statements.count {
                return super.visit(node)
            }
            body = body.with(\.statements, filtered)
            return super.visit(node.with(\.body, body))
        }

        private func isKernelOverrideInit(_ node: InitializerDeclSyntax) -> Bool {
            node.modifiers.contains { $0.name.text == "override" }
                && node.signature.parameterClause.parameters.isEmpty
        }

        private func isBootstrapCall(_ item: CodeBlockItemSyntax) -> Bool {
            let text = item.item.description
            return KoRegroupAnchor.kernelBootstrapMethods.contains { method in
                text.contains("\(method)(")
            }
        }
    }
}
