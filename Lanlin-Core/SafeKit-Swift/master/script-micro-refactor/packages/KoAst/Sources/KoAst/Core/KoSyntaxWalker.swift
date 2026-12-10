import SwiftSyntax

class KoSyntaxWalker: SyntaxVisitor {
    let sourceFile: KoSourceFile

    init(sourceFile: KoSourceFile) {
        self.sourceFile = sourceFile
        super.init(viewMode: .sourceAccurate)
    }
}
