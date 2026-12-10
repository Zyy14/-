import SwiftSyntax

enum KoRegroupSyntaxTreeSearch {
    static func classDecl(in tree: SourceFileSyntax, named typeName: String) -> ClassDeclSyntax? {
        var found: ClassDeclSyntax?
        let visitor = Visitor(typeName: typeName) { found = $0 }
        visitor.walk(tree)
        return found
    }

    static func functionDecl(in tree: SourceFileSyntax, named methodName: String) -> FunctionDeclSyntax? {
        var found: FunctionDeclSyntax?
        let visitor = FuncVisitor(methodName: methodName) { found = $0 }
        visitor.walk(tree)
        return found
    }

    private final class Visitor: SyntaxVisitor {
        private let typeName: String
        private let onMatch: (ClassDeclSyntax) -> Void

        init(typeName: String, onMatch: @escaping (ClassDeclSyntax) -> Void) {
            self.typeName = typeName
            self.onMatch = onMatch
            super.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: ClassDeclSyntax) -> SyntaxVisitorContinueKind {
            if node.name.text == typeName {
                onMatch(node)
                return .skipChildren
            }
            return .visitChildren
        }
    }

    private final class FuncVisitor: SyntaxVisitor {
        private let methodName: String
        private let onMatch: (FunctionDeclSyntax) -> Void

        init(methodName: String, onMatch: @escaping (FunctionDeclSyntax) -> Void) {
            self.methodName = methodName
            self.onMatch = onMatch
            super.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
            if node.name.text == methodName {
                onMatch(node)
            }
            return .visitChildren
        }
    }
}
