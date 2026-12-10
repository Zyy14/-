import SwiftSyntax

enum KoLocalNameCollector {
    static func collect(from body: CodeBlockSyntax?) -> Set<String> {
        guard let body else { return [] }
        let walker = Walker()
        walker.walk(body)
        return walker.names
    }

    private final class Walker: SyntaxVisitor {
        var names = Set<String>()

        init() {
            super.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: PatternBindingSyntax) -> SyntaxVisitorContinueKind {
            collect(pattern: node.pattern)
            return .visitChildren
        }

        override func visit(_ node: IdentifierPatternSyntax) -> SyntaxVisitorContinueKind {
            names.insert(node.identifier.text)
            return .skipChildren
        }

        private func collect(pattern: PatternSyntax) {
            if let identifier = pattern.as(IdentifierPatternSyntax.self) {
                names.insert(identifier.identifier.text)
                return
            }
            if let tuple = pattern.as(TuplePatternSyntax.self) {
                tuple.elements.forEach { collect(pattern: $0.pattern) }
            }
        }
    }
}
