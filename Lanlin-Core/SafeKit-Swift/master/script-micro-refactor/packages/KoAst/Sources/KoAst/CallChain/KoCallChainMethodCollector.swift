import SwiftParser
import SwiftSyntax

enum KoCallChainRunFinder {
  static func consecutiveRuns(in items: [KoCallChainBodyItem]) -> [Range<Int>] {
    var runs: [Range<Int>] = []
    var runStart: Int?
    for (index, item) in items.enumerated() {
      if item.isEligibleVoidKoCall {
        if runStart == nil { runStart = index }
      } else if let start = runStart {
        if index - start >= 2 {
          runs.append(start..<index)
        }
        runStart = nil
      }
    }
    if let start = runStart, items.count - start >= 2 {
      runs.append(start..<items.count)
    }
    return runs
  }
}

enum KoCallChainCallMatcher {
  static func isEligibleVoidKoCall(_ item: CodeBlockItemSyntax) -> Bool {
    guard let expression = expression(from: item) else { return false }
    guard let call = functionCall(from: expression) else { return false }
    guard call.arguments.isEmpty, call.trailingClosure == nil else { return false }
    guard let name = calleeName(call.calledExpression) else { return false }
    return KoCallChainEligibility.isKoVoidCallName(name)
  }

  private static func expression(from item: CodeBlockItemSyntax) -> ExprSyntax? {
    switch item.item {
    case .expr(let expr):
      return expr
    case .stmt(let stmt):
      if let exprStmt = stmt.as(ExpressionStmtSyntax.self) {
        return exprStmt.expression
      }
      return nil
    case .decl:
      return nil
    }
  }

  private static func functionCall(from expression: ExprSyntax) -> FunctionCallExprSyntax? {
    if let call = expression.as(FunctionCallExprSyntax.self) {
      return call
    }
    if let awaitExpr = expression.as(AwaitExprSyntax.self) {
      return awaitExpr.expression.as(FunctionCallExprSyntax.self)
    }
    return nil
  }

  private static func calleeName(_ expression: ExprSyntax) -> String? {
    if let ref = expression.as(DeclReferenceExprSyntax.self) {
      return ref.baseName.text
    }
    if let member = expression.as(MemberAccessExprSyntax.self) {
      return member.declName.baseName.text
    }
    return nil
  }

  static func statementSourceText(from item: CodeBlockItemSyntax) -> String {
    var text = item.description
    while text.first == "\n" { text.removeFirst() }
    while text.last == "\n" { text.removeLast() }
    let trailing = item.trailingTrivia.description
    if trailing.contains("//") {
      text += trailing
    }
    return text.trimmingCharacters(in: .newlines)
  }
}

final class KoCallChainMethodCollector: SyntaxVisitor {
  private var methods: [KoCallChainCollectedMethod] = []
  private let file: String
  private var extensionStack: [String] = []
  private var containerStack: [String] = []

  init(file: String) {
    self.file = file
    super.init(viewMode: .sourceAccurate)
  }

  func collect(tree: SourceFileSyntax) -> [KoCallChainCollectedMethod] {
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
    guard KoCallChainEligibility.isKoMethodName(name) else { return .skipChildren }

    let attrs = node.attributes.compactMap { $0.as(AttributeSyntax.self)?.attributeName.trimmedDescription }
    let modifiers = node.modifiers.map(\.name.text)
    let isStatic = modifiers.contains("static") || modifiers.contains("class")
    let extendedType = extensionStack.last ?? containerStack.last

    guard let body = node.body else { return .skipChildren }
    var bodyItems: [KoCallChainBodyItem] = []
    for (index, item) in body.statements.enumerated() {
      bodyItems.append(
        KoCallChainBodyItem(
          index: index,
          sourceText: KoCallChainCallMatcher.statementSourceText(from: item),
          isEligibleVoidKoCall: KoCallChainCallMatcher.isEligibleVoidKoCall(item)
        )
      )
    }

    methods.append(
      KoCallChainCollectedMethod(
        name: name,
        file: file,
        extendedType: extendedType,
        isStatic: isStatic,
        hasObjcAttribute: attrs.contains(where: { $0 == "objc" || $0.hasPrefix("objc(") }),
        isOverride: modifiers.contains("override"),
        bodyItems: bodyItems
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
