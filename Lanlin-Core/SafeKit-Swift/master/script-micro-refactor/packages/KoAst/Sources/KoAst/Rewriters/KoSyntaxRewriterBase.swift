import SwiftSyntax

/// Base class for syntax-tree rewrite passes.
class KoSyntaxRewriterBase: SyntaxRewriter {
    let sourceFile: KoSourceFile

    init(sourceFile: KoSourceFile) {
        self.sourceFile = sourceFile
        super.init(viewMode: .sourceAccurate)
    }
}
