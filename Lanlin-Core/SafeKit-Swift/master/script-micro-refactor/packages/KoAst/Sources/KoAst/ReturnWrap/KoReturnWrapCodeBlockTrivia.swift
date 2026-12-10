import SwiftSyntax

enum KoReturnWrapCodeBlockTrivia {
  /// 与块内上一条语句对齐：补换行并沿用 anchor 行的缩进空格。
  static func syncStatementLeadingTrivia(_ trivia: Trivia, anchor: Trivia) -> Trivia {
    let indent = indentSpaceCount(from: anchor)
    var pieces: [TriviaPiece] = [.newlines(1)]
    if indent > 0 {
      pieces.append(.spaces(indent))
    }
    pieces.append(contentsOf: suffixPieces(from: trivia))
    return Trivia(pieces: pieces)
  }

  static func indentSpaceCount(from trivia: Trivia) -> Int {
    for piece in trivia.pieces {
      if case let .spaces(count) = piece {
        return count
      }
    }
    return 0
  }

  static func outerIndent(from trivia: Trivia, defaultSpaces: Int = 8) -> String {
    let count = indentSpaceCount(from: trivia)
    return String(repeating: " ", count: count > 0 ? count : defaultSpaces)
  }

  static func bodyIndent(fromOuter outer: String, step: Int = 4) -> String {
    outer + String(repeating: " ", count: step)
  }

  static func codeBlockItems(
    lines: [String],
    leadingTrivia: Trivia,
    outerIndent: String
  ) -> [CodeBlockItemSyntax] {
    let indentTrivia = Trivia(pieces: [.newlines(1), .spaces(outerIndent.count)])
    return lines.enumerated().map { index, line in
      let trivia = index == 0 ? leadingTrivia : indentTrivia
      return KoReturnWrapSyntaxFactory.parseCodeBlockItem(line)
        .with(\.leadingTrivia, trivia)
    }
  }

  private static func suffixPieces(from trivia: Trivia) -> [TriviaPiece] {
    var skippedPrefix = true
    var result: [TriviaPiece] = []
    for piece in trivia.pieces {
      switch piece {
      case .newlines, .spaces:
        if skippedPrefix { continue }
        result.append(piece)
      default:
        skippedPrefix = false
        result.append(piece)
      }
    }
    return result
  }
}
