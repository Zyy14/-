import Foundation
import SwiftSyntax

enum KoReturnWrapTypeAnalysis {
  static func isOptionalType(_ typeText: String) -> Bool {
    let trimmed = typeText.trimmingCharacters(in: .whitespacesAndNewlines)
    if trimmed.hasSuffix("?") { return true }
    if trimmed.hasPrefix("Optional<"), trimmed.hasSuffix(">") { return true }
    return false
  }

  /// `String?` → `String`；`Optional<Int>` → `Int`
  static func optionalStrippedType(_ typeText: String) -> String {
    var trimmed = typeText.trimmingCharacters(in: .whitespacesAndNewlines)
    if trimmed.hasSuffix("?") {
      return String(trimmed.dropLast()).trimmingCharacters(in: .whitespacesAndNewlines)
    }
    if trimmed.hasPrefix("Optional<"), trimmed.hasSuffix(">") {
      trimmed = String(trimmed.dropFirst("Optional<".count).dropLast())
      return trimmed.trimmingCharacters(in: .whitespacesAndNewlines)
    }
    return trimmed
  }

  static func isNilLiteral(_ exprText: String) -> Bool {
    exprText.trimmingCharacters(in: .whitespacesAndNewlines) == "nil"
  }

  static func isNilExpression(_ expr: ExprSyntax) -> Bool {
    expr.is(NilLiteralExprSyntax.self) || isNilLiteral(expr.trimmedDescription)
  }

  /// 包装 `return nil` 时为字面量补上可选类型，避免 `Set([nil])` 等无法推断的写法。
  static func typedNilLiteral(for typeText: String) -> String {
    "nil as \(typeText.trimmingCharacters(in: .whitespacesAndNewlines))"
  }

  static func payloadExpression(_ exprText: String, originalType: String) -> String {
    if isNilLiteral(exprText), isOptionalType(originalType) {
      return typedNilLiteral(for: originalType)
    }
    return exprText
  }

  /// `[T]` 包裹要求元素类型一致，仅基础标量（及可选）可用数组策略。
  static func supportsHomogeneousArrayWrap(_ typeText: String) -> Bool {
    KoBasicParamType(typeText: optionalStrippedType(typeText)) != nil
  }

  /// `Set` 包裹要求元素 `Hashable`，仅基础标量（及可选）可用。
  static func supportsSetWrap(_ typeText: String) -> Bool {
    supportsHomogeneousArrayWrap(typeText)
  }

  /// `[String]`、`Array<String>` 为数组；`[String: Any]` 为字典。
  static func isArrayTypeText(_ typeText: String) -> Bool {
    let stripped = optionalStrippedType(typeText).trimmingCharacters(in: .whitespacesAndNewlines)
    if stripped.hasPrefix("Array<"), stripped.hasSuffix(">") { return true }
    guard stripped.hasPrefix("["), stripped.hasSuffix("]") else { return false }
    let inner = String(stripped.dropFirst().dropLast())
    return !inner.contains(":")
  }
}
