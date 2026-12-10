import Foundation
import SwiftSyntax

enum KoVoidMergeCallRewriter {
  static func rewrite(
    source: String,
    catalog: [String: KoVoidMergeCallReplacement],
    fileName: String
  ) -> String? {
    guard !catalog.isEmpty else { return nil }
    let file = KoSourceFile(
      url: URL(fileURLWithPath: fileName),
      relativePath: fileName,
      text: source
    )
    let tree = KoSyntaxParser.parse(file: file)
    let rewriter = CallSiteRewriter(sourceFile: file, catalog: catalog)
    let text = rewriter.visit(tree).description
    return text == source ? nil : text
  }

  private final class CallSiteRewriter: KoSyntaxRewriterBase {
    private let catalog: [String: KoVoidMergeCallReplacement]

    init(sourceFile: KoSourceFile, catalog: [String: KoVoidMergeCallReplacement]) {
      self.catalog = catalog
      super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
      guard let replacement = matchReplacement(node) else {
        return super.visit(node)
      }
      let visited = super.visit(node)
      guard let call = visited.as(FunctionCallExprSyntax.self) else {
        return visited
      }
      return rewriteCall(call, replacement: replacement)
    }

    private func matchReplacement(_ node: FunctionCallExprSyntax) -> KoVoidMergeCallReplacement? {
      guard let methodName = KoVoidMergeCallClassification.methodName(from: node) else { return nil }
      guard KoVoidMergeEligibility.isKoMethodName(methodName) else { return nil }
      guard node.arguments.isEmpty else { return nil }
      let callIsStatic = KoVoidMergeCallClassification.callLooksStatic(node.calledExpression)
      let primary = KoVoidMergePlanCatalog.key(name: methodName, isStatic: callIsStatic)
      if let hit = catalog[primary] { return hit }
      return catalog[KoVoidMergePlanCatalog.key(name: methodName, isStatic: !callIsStatic)]
    }

    private static func methodName(from node: FunctionCallExprSyntax) -> String? {
      KoVoidMergeCallClassification.methodName(from: node)
    }

    private static func callLooksStatic(_ expression: ExprSyntax) -> Bool {
      KoVoidMergeCallClassification.callLooksStatic(expression)
    }

    private func rewriteCall(
      _ node: FunctionCallExprSyntax,
      replacement: KoVoidMergeCallReplacement
    ) -> ExprSyntax {
      let callIsStatic = Self.callLooksStatic(node.calledExpression)
      let mergedCall = KoVoidMergeCodeGen.callText(
        replacement: replacement,
        callIsStatic: callIsStatic
      )
      let combined: String
      if let member = node.calledExpression.as(MemberAccessExprSyntax.self), member.base != nil {
        let baseText = member.base!.trimmedDescription
        combined = "\(baseText).\(mergedCall)"
      } else {
        combined = mergedCall
      }
      return KoReturnWrapSyntaxFactory.parseExpr(combined)
        .with(\.leadingTrivia, node.leadingTrivia)
        .with(\.trailingTrivia, node.trailingTrivia)
    }
  }
}

private extension SyntaxProtocol {
  var trimmedDescription: String {
    description.trimmingCharacters(in: .whitespacesAndNewlines)
  }
}
