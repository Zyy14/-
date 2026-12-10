import SwiftParser
import SwiftSyntax

enum KoSyntaxParser {
    static func parse(file: KoSourceFile) -> SourceFileSyntax {
        Parser.parse(source: file.text)
    }
}
