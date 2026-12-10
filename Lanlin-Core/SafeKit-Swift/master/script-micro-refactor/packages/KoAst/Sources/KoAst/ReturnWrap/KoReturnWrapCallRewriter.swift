import Foundation
import SwiftSyntax

enum KoReturnWrapCallRewriter {
  static func rewrite(source: String, catalog: [String: KoReturnWrapPlan], fileName: String) -> String? {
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
    private let catalog: [String: KoReturnWrapPlan]

    init(sourceFile: KoSourceFile, catalog: [String: KoReturnWrapPlan]) {
      self.catalog = catalog
      super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: CodeBlockSyntax) -> CodeBlockSyntax {
      let visited = super.visit(node)
      var items = Array(visited.statements)
      guard items.count > 1 else { return visited }
      for index in 1..<items.count {
        items[index - 1] = Self.ensureTrailingNewline(items[index - 1])
        items[index] = items[index].with(
          \.leadingTrivia,
          KoReturnWrapCodeBlockTrivia.syncStatementLeadingTrivia(
            items[index].leadingTrivia,
            anchor: items[index - 1].leadingTrivia
          )
        )
      }
      return visited.with(\.statements, CodeBlockItemListSyntax(items))
    }

    override func visit(_ node: ClosureExprSyntax) -> ExprSyntax {
      let visited = super.visit(node)
      guard var closure = visited.as(ClosureExprSyntax.self),
            let last = closure.statements.last,
            case let .expr(expr) = last.item,
            let call = expr.as(FunctionCallExprSyntax.self),
            let plan = matchPlan(call),
            case .voidToTyped = plan.strategy
      else { return visited }
      let callText = call.trimmedDescription
      let discard = KoReturnWrapSyntaxFactory.parseExpr("_ = \(callText)")
      var items = Array(closure.statements.dropLast())
      items.append(
        CodeBlockItemSyntax(
          leadingTrivia: last.leadingTrivia,
          item: .expr(discard),
          trailingTrivia: last.trailingTrivia
        )
      )
      closure = closure.with(\.statements, CodeBlockItemListSyntax(items))
      return ExprSyntax(closure)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
      guard let plan = matchPlan(node), needsUnwrap(plan) else {
        return super.visit(node)
      }
      let visited = super.visit(node)
      guard let call = visited.as(FunctionCallExprSyntax.self) else {
        return visited
      }
      if isDiscardedStatementCall(call) {
        return visited
      }
      return wrapCall(call, plan: plan)
    }

    /// 独立语句上的 void 调用：返回值本就丢弃，不做 collection/carrier unwrap（避免 `.first!` / `["ko_v0"]` 粘到上一行）。
    /// 单表达式函数/闭包的隐式 `return` 必须 unwrap，不能当作丢弃。
    private func isDiscardedStatementCall(_ node: FunctionCallExprSyntax) -> Bool {
      guard let item = node.parent?.as(CodeBlockItemSyntax.self),
            case let .expr(expr) = item.item,
            expr == ExprSyntax(node)
      else { return false }
      var ancestor: Syntax? = item.parent
      while let current = ancestor {
        if let closure = current.as(ClosureExprSyntax.self) {
          return !isImplicitReturnExpression(item, in: closure)
        }
        if let function = current.as(FunctionDeclSyntax.self) {
          return !isImplicitReturnExpression(item, in: function)
        }
        if let initializer = current.as(InitializerDeclSyntax.self) {
          return !isImplicitReturnExpression(item, in: initializer)
        }
        if current.is(DeinitializerDeclSyntax.self) {
          return true
        }
        ancestor = current.parent
      }
      return false
    }

    /// Swift 单表达式闭包体的唯一 `.expr` 语句即隐式 return。
    private func isImplicitReturnExpression(
      _ item: CodeBlockItemSyntax,
      in closure: ClosureExprSyntax
    ) -> Bool {
      guard closure.statements.count == 1 else { return false }
      return closure.statements.first == item
    }

    /// Swift 单表达式函数/初始化器体的最后一条 `.expr` 语句即隐式 return。
    private func isImplicitReturnExpression(
      _ item: CodeBlockItemSyntax,
      in function: FunctionDeclSyntax
    ) -> Bool {
      guard let returnType = function.signature.returnClause?.type.trimmedDescription else {
        return false
      }
      let trimmed = returnType.trimmingCharacters(in: .whitespacesAndNewlines)
      guard !trimmed.isEmpty, trimmed != "Void" else { return false }
      guard let body = function.body, body.statements.count == 1 else { return false }
      return body.statements.first == item
    }

    private func isImplicitReturnExpression(
      _ item: CodeBlockItemSyntax,
      in initializer: InitializerDeclSyntax
    ) -> Bool {
      guard let body = initializer.body, body.statements.count == 1 else { return false }
      return body.statements.first == item
    }

    private func needsUnwrap(_ plan: KoReturnWrapPlan) -> Bool {
      switch plan.strategy {
      case .voidToTyped:
        return false
      case .collection, .carrier:
        return true
      }
    }

    private func matchPlan(_ node: FunctionCallExprSyntax) -> KoReturnWrapPlan? {
      guard let methodName = Self.methodName(from: node),
            KoReturnWrapEligibility.isKoPrefixedMethodName(methodName)
      else { return nil }
      let callIsStatic = Self.callLooksStatic(node.calledExpression)
      let primary = KoReturnWrapPlanCatalog.key(name: methodName, isStatic: callIsStatic)
      if let plan = catalog[primary] { return plan }
      return catalog[KoReturnWrapPlanCatalog.key(name: methodName, isStatic: !callIsStatic)]
    }

    private static func methodName(from node: FunctionCallExprSyntax) -> String? {
      if let member = node.calledExpression.as(MemberAccessExprSyntax.self) {
        return member.declName.baseName.text
      }
      if let ref = node.calledExpression.as(DeclReferenceExprSyntax.self) {
        return ref.baseName.text
      }
      return nil
    }

    /// `ko_foo()` 在类型体内为实例调用；`KoType.ko_foo()` 为 static。
    private static func callLooksStatic(_ expression: ExprSyntax) -> Bool {
      guard let member = expression.as(MemberAccessExprSyntax.self) else { return false }
      guard let base = member.base else { return true }
      if KoParamCallMatcher.isStaticCall(expression) { return true }
      if let ref = base.as(DeclReferenceExprSyntax.self) {
        let name = ref.baseName.text
        return name.first?.isUppercase == true && name != "self"
      }
      return false
    }

    private func wrapCall(_ node: FunctionCallExprSyntax, plan: KoReturnWrapPlan) -> ExprSyntax {
      let suffix: String
      switch plan.strategy {
      case .voidToTyped:
        return ExprSyntax(node)
      case let .collection(_, _, _, access):
        suffix = access.suffix
      case let .carrier(_, _, access):
        suffix = access.suffix
      }
      let callText = node.trimmedDescription
      // 括号避免 `]] .map` / `.0else` / `} else` 等粘连或链式调用断裂。
      let combined = "(\(callText)\(suffix)) "
      return KoReturnWrapSyntaxFactory.parseExpr(combined)
    }

    private static func ensureTrailingNewline(_ item: CodeBlockItemSyntax) -> CodeBlockItemSyntax {
      if item.trailingTrivia.pieces.contains(where: { if case .newlines = $0 { return true }; return false }) {
        return item
      }
      return item.with(\.trailingTrivia, item.trailingTrivia + Trivia(pieces: [.newlines(1)]))
    }
  }
}
