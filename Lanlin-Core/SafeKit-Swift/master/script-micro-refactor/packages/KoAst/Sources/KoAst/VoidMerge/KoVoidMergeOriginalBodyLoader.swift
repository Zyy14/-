import SwiftParser
import SwiftSyntax

enum KoVoidMergeOriginalBodyLoader {
  static func bodyText(methodName: String, source: String) -> String? {
    let tree = Parser.parse(source: source)
    let visitor = Loader(targetName: methodName, source: source)
    visitor.walk(tree)
    return visitor.bodyText
  }

  private final class Loader: SyntaxVisitor {
    let targetName: String
    let source: String
    var bodyText: String?

    init(targetName: String, source: String) {
      self.targetName = targetName
      self.source = source
      super.init(viewMode: .sourceAccurate)
    }

    override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
      guard node.name.text == targetName, let body = node.body else { return .skipChildren }
      bodyText = KoVoidMergeBodyExtractor.bodyInteriorSource(from: body, in: source)
      return .skipChildren
    }
  }
}
