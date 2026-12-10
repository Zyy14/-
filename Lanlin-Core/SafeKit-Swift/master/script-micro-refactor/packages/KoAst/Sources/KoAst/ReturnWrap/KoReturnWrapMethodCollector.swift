import SwiftParser
import SwiftSyntax

final class KoReturnWrapMethodCollector: SyntaxVisitor {
  private var methods: [Internal] = []
  private let file: String
  init(file: String) {
    self.file = file
    super.init(viewMode: .sourceAccurate)
  }

  func collect(tree: SourceFileSyntax) -> [KoReturnWrapCollectedMethod] {
    methods = []
    walk(tree)
    return methods.map {
      KoReturnWrapCollectedMethod(
        name: $0.name,
        file: file,
        isStatic: $0.isStatic,
        hasObjcAttribute: $0.hasObjc,
        isOverride: $0.isOverride,
        returnTypeText: $0.returnTypeText
      )
    }
  }

  override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
    let name = node.name.text
    guard KoReturnWrapEligibility.isKoMethodName(name) else { return .skipChildren }

    let attrs = node.attributes.compactMap { $0.as(AttributeSyntax.self)?.attributeName.trimmedDescription }
    let modifiers = node.modifiers.map(\.name.text)
    let returnTypeText = node.signature.returnClause.map { $0.type.trimmedDescription }

    methods.append(
      Internal(
        name: name,
        isStatic: modifiers.contains("static"),
        hasObjc: attrs.contains("objc"),
        isOverride: modifiers.contains("override"),
        returnTypeText: returnTypeText
      )
    )
    return .skipChildren
  }

  private struct Internal {
    let name: String
    let isStatic: Bool
    let hasObjc: Bool
    let isOverride: Bool
    let returnTypeText: String?
  }
}
