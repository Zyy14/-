import SwiftParser
import SwiftSyntax

enum KoSplitFunctionIndex {
    /// 包含块标注行的最小函数范围（避免多个 `init` 同名时匹配错）
    static func enclosingFunction(
        in functions: [KoSplitFunctionSpan],
        startMarkerLine: Int,
        endMarkerLine: Int
    ) -> KoSplitFunctionSpan? {
        functions
            .filter { startMarkerLine >= $0.startLine && endMarkerLine <= $0.endLine }
            .min(by: { ($0.endLine - $0.startLine) < ($1.endLine - $1.startLine) })
    }

    static func collect(from file: KoSourceFile) -> [KoSplitFunctionSpan] {
        let tree = KoSyntaxParser.parse(file: file)
        let converter = SourceLocationConverter(fileName: file.relativePath, tree: tree)
        let visitor = Visitor(converter: converter)
        visitor.walk(tree)
        return visitor.spans
    }

    private struct Scope {
        let closeLine: Int
    }

    private final class Visitor: SyntaxVisitor {
        private let converter: SourceLocationConverter
        private(set) var spans: [KoSplitFunctionSpan] = []

        private var scopeStack: [Scope] = []

        init(converter: SourceLocationConverter) {
            self.converter = converter
            super.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: ExtensionDeclSyntax) -> SyntaxVisitorContinueKind {
            let closeLine = node.endLocation(converter: converter).line
            scopeStack.append(Scope(closeLine: closeLine))
            return .visitChildren
        }

        override func visitPost(_ node: ExtensionDeclSyntax) {
            _ = scopeStack.popLast()
        }

        override func visit(_ node: ClassDeclSyntax) -> SyntaxVisitorContinueKind {
            let closeLine = node.endLocation(converter: converter).line
            scopeStack.append(Scope(closeLine: closeLine))
            return .visitChildren
        }

        override func visitPost(_ node: ClassDeclSyntax) {
            _ = scopeStack.popLast()
        }

        override func visit(_ node: InitializerDeclSyntax) -> SyntaxVisitorContinueKind {
            appendSpan(name: "init", start: node, end: node, returnTypeText: "Void")
            return .skipChildren
        }

        override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
            let name = node.name.text
            let isKo = name.hasPrefix("ko_") && !name.hasPrefix("ko_objc_")
            let isOverride = node.modifiers.contains { $0.name.text == "override" }
            guard isKo || isOverride else {
                return .skipChildren
            }
            let returnTypeText: String
            if let returnClause = node.signature.returnClause {
                returnTypeText = returnClause.type.trimmedDescription
            } else {
                returnTypeText = "Void"
            }
            appendSpan(name: name, start: node, end: node, returnTypeText: returnTypeText)
            return .skipChildren
        }

        private func appendSpan(
            name: String,
            start: some SyntaxProtocol,
            end: some SyntaxProtocol,
            returnTypeText: String
        ) {
            let startLine = start.startLocation(converter: converter).line
            let endLine = end.endLocation(converter: converter).line
            let insertLine = scopeStack.last?.closeLine ?? endLine + 1
            spans.append(
                KoSplitFunctionSpan(
                    name: name,
                    startLine: startLine,
                    endLine: endLine,
                    helperInsertLine: insertLine,
                    returnTypeText: returnTypeText
                )
            )
        }
    }
}
