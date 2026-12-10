import SwiftParser
import SwiftSyntax

final class KoVoidMergeMethodCollector: SyntaxVisitor {
  private var methods: [KoVoidMergeCollectedMethod] = []
  private let file: String
  private let source: String
  private var extensionStack: [String] = []
  private var containerStack: [String] = []

  init(file: String, source: String) {
    self.file = file
    self.source = source
    super.init(viewMode: .sourceAccurate)
  }

  func collect(tree: SourceFileSyntax) -> [KoVoidMergeCollectedMethod] {
    methods = []
    walk(tree)
    return methods
  }

  override func visit(_ node: ClassDeclSyntax) -> SyntaxVisitorContinueKind {
    containerStack.append(node.name.text)
    return .visitChildren
  }

  override func visitPost(_ node: ClassDeclSyntax) {
    _ = containerStack.popLast()
  }

  override func visit(_ node: StructDeclSyntax) -> SyntaxVisitorContinueKind {
    containerStack.append(node.name.text)
    return .visitChildren
  }

  override func visitPost(_ node: StructDeclSyntax) {
    _ = containerStack.popLast()
  }

  override func visit(_ node: ExtensionDeclSyntax) -> SyntaxVisitorContinueKind {
    extensionStack.append(node.extendedType.trimmedDescription)
    return .visitChildren
  }

  override func visitPost(_ node: ExtensionDeclSyntax) {
    _ = extensionStack.popLast()
  }

  override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
    let name = node.name.text
    guard KoVoidMergeEligibility.isKoMethodName(name) else { return .skipChildren }

    let attrs = node.attributes.compactMap { $0.as(AttributeSyntax.self)?.attributeName.trimmedDescription }
    let availabilityAttributes = KoAvailabilitySupport.availabilityAttributes(from: node.attributes)
    let modifiers = node.modifiers.map(\.name.text)
    let isStatic = modifiers.contains("static") || modifiers.contains("class")
    let params = node.signature.parameterClause.parameters
    let returnTypeText = node.signature.returnClause.map { $0.type.trimmedDescription }

    guard params.isEmpty else { return .skipChildren }
    guard returnTypeText == nil else { return .skipChildren }

    let bodyStatements = KoVoidMergeBodyExtractor.bodyStatements(from: node.body, source: source)
    let extendedType = extensionStack.last ?? containerStack.last

    methods.append(
      KoVoidMergeCollectedMethod(
        name: name,
        file: file,
        extendedType: extendedType,
        isStatic: isStatic,
        hasObjcAttribute: attrs.contains(where: { $0 == "objc" || $0.hasPrefix("objc(") }),
        isOverride: modifiers.contains("override"),
        availabilityAttributes: availabilityAttributes,
        bodyStatements: bodyStatements
      )
    )
    return .skipChildren
  }
}

private extension SyntaxProtocol {
  var trimmedDescription: String {
    description.trimmingCharacters(in: .whitespacesAndNewlines)
  }
}
