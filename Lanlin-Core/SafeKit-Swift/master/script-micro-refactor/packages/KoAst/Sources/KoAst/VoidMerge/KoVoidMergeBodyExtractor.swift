import SwiftSyntax

enum KoVoidMergeBodyExtractor {
  /// 提取方法体完整源码（`{` 与 `}` 之间），保留全部语句、注释与 trivia。
  static func bodyStatements(from body: CodeBlockSyntax?, source: String) -> [String] {
    guard let body else { return [] }
    let text = bodyInteriorSource(from: body, in: source)
    guard !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return [] }
    return [text]
  }

  static func bodyInteriorSource(from body: CodeBlockSyntax, in source: String) -> String {
    let start = body.leftBrace.endPosition.utf8Offset
    let end = body.rightBrace.position.utf8Offset
    guard start >= 0, end >= start else { return fallbackBodyText(from: body) }
    guard var text = utf8Slice(in: source, from: start, to: end) else {
      return fallbackBodyText(from: body)
    }
    let braceLeading = body.rightBrace.leadingTrivia.description
    if !braceLeading.isEmpty {
      let trimmedLeading = braceLeading.trimmingCharacters(in: .whitespacesAndNewlines)
      if !trimmedLeading.isEmpty,
         !text.trimmingCharacters(in: .whitespacesAndNewlines).hasSuffix(trimmedLeading) {
        text += braceLeading
      }
    }
    return text.trimmingCharacters(in: .whitespacesAndNewlines)
  }

  /// 将分支内全部语句统一缩进到 `baseIndent`，保留语句间相对缩进。
  static func indentBranchBody(_ statements: [String], baseIndent: String) -> [String] {
    let sourceBase = methodBodySourceBase(in: statements)
    return statements.map { indentStatement($0, sourceBase: sourceBase, baseIndent: baseIndent) }
  }

  static func indentStatement(_ statement: String, baseIndent: String) -> String {
    let sourceBase = methodBodySourceBase(in: [statement])
    return indentStatement(statement, sourceBase: sourceBase, baseIndent: baseIndent)
  }

  private static func fallbackBodyText(from body: CodeBlockSyntax) -> String {
    body.statements
      .map(statementSourceText(from:))
      .joined(separator: "\n")
      .trimmingCharacters(in: .whitespacesAndNewlines)
  }

  /// 保留 `CodeBlockItem` 的 leading/trailing trivia（含附着注释），仅去掉首尾换行。
  private static func statementSourceText(from item: CodeBlockItemSyntax) -> String {
    var text = item.description
    while text.first == "\n" {
      text.removeFirst()
    }
    while text.last == "\n" {
      text.removeLast()
    }
    let trailing = item.trailingTrivia.description
    if trailing.contains("//") {
      text += trailing
    }
    return text.trimmingCharacters(in: .whitespacesAndNewlines)
  }

  private static func utf8Slice(in source: String, from start: Int, to end: Int) -> String? {
    guard start <= end, end <= source.utf8.count else { return nil }
    let utf8 = source.utf8
    let startIndex = utf8.index(utf8.startIndex, offsetBy: start)
    let endIndex = utf8.index(utf8.startIndex, offsetBy: end)
    return String(utf8[startIndex..<endIndex])
  }

  /// 各语句非注释行的最小缩进取最大值，作为方法体基准列（忽略 0 列注释行）。
  private static func methodBodySourceBase(in statements: [String]) -> Int {
    let bases = statements.map { minimumLeadingIndent(in: [$0], includeComments: false) }
    return bases.max() ?? 0
  }

  private static func minimumLeadingIndent(
    in statements: [String],
    includeComments: Bool
  ) -> Int {
    statements
      .flatMap { $0.split(separator: "\n", omittingEmptySubsequences: false) }
      .compactMap { line -> Int? in
        let text = String(line)
        let trimmed = text.trimmingCharacters(in: .whitespaces)
        if trimmed.isEmpty { return nil }
        if !includeComments && trimmed.hasPrefix("//") { return nil }
        return leadingSpaceCount(text)
      }
      .min() ?? 0
  }

  private static func indentStatement(
    _ statement: String,
    sourceBase: Int,
    baseIndent: String
  ) -> String {
    let lines = statement.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
    return lines.map { line in
      let trimmed = line.trimmingCharacters(in: .whitespaces)
      if trimmed.isEmpty { return "" }
      let relative = max(0, leadingSpaceCount(line) - sourceBase)
      return baseIndent + String(repeating: " ", count: relative) + trimmed
    }.joined(separator: "\n")
  }

  private static func leadingSpaceCount(_ line: String) -> Int {
    line.prefix(while: { $0 == " " }).count
  }
}
