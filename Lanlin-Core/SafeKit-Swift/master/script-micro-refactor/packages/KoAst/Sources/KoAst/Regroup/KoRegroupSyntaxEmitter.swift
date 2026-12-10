import Foundation
import SwiftBasicFormat
import SwiftSyntax

/// AST 改写后的 Swift 输出：统一走 BasicFormat，避免 `statement.description` 拼接丢 `in`/粘行。
enum KoRegroupSyntaxEmitter {
    private static let formatter = BasicFormat(indentationWidth: .spaces(4))

    static func emitCodeBlockBody(_ body: CodeBlockSyntax) -> String {
        let formatted = body.formatted(using: formatter).description
        return stripOuterBraces(formatted).trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func emitSourceFile(_ file: SourceFileSyntax) -> String {
        var text = file.formatted(using: formatter).description
        if !text.hasSuffix("\n") {
            text += "\n"
        }
        return text
    }

    private static func stripOuterBraces(_ text: String) -> String {
        var result = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard result.hasPrefix("{"), result.hasSuffix("}") else { return result }
        result.removeFirst()
        result.removeLast()
        return result.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
