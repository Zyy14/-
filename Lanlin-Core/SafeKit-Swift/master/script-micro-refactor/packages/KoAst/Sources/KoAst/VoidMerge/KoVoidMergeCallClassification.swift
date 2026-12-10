import SwiftSyntax

/// void-merge 调用点改写与语义校验共用的 static / 实参匹配规则。
enum KoVoidMergeCallClassification {
  static func methodName(from node: FunctionCallExprSyntax) -> String? {
    if let member = node.calledExpression.as(MemberAccessExprSyntax.self) {
      return member.declName.baseName.text
    }
    if let ref = node.calledExpression.as(DeclReferenceExprSyntax.self) {
      return ref.baseName.text
    }
    return nil
  }

  static func callLooksStatic(_ expression: ExprSyntax) -> Bool {
    guard let member = expression.as(MemberAccessExprSyntax.self) else { return false }
    guard let base = member.base else { return true }
    if KoParamCallMatcher.isStaticCall(expression) { return true }
    if let ref = base.as(DeclReferenceExprSyntax.self) {
      let name = ref.baseName.text
      return name.first?.isUppercase == true && name != "self"
    }
    return false
  }

  static func matchesVoidMergeReplacement(
    _ node: FunctionCallExprSyntax,
    methodName: String,
    literal: String?,
    isStatic: Bool
  ) -> Bool {
    guard Self.methodName(from: node) == methodName else { return false }
    if let literal {
      guard node.arguments.count == 1 else { return false }
      guard node.arguments.first?.expression.trimmedDescription == literal else { return false }
    } else {
      guard node.arguments.isEmpty else { return false }
    }
    return callLooksStatic(node.calledExpression) == isStatic
  }
}

private extension SyntaxProtocol {
  var trimmedDescription: String {
    description.trimmingCharacters(in: .whitespacesAndNewlines)
  }
}
