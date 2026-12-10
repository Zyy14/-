import SwiftParser
import SwiftSyntax

enum KoReturnWrapSyntaxFactory {
  static func makeReturnClause(typeText: String) -> ReturnClauseSyntax {
    ReturnClauseSyntax(
      arrow: .arrowToken(trailingTrivia: .space),
      type: parseType(typeText)
    )
  }

  static func parseType(_ text: String) -> TypeSyntax {
    let source = "func _ko_return_wrap_type_probe() -> \(text) {}\n"
    let tree = Parser.parse(source: source)
    guard
      let item = tree.statements.first?.item.as(FunctionDeclSyntax.self),
      let type = item.signature.returnClause?.type
    else {
      return TypeSyntax(IdentifierTypeSyntax(name: .identifier("Void")))
    }
    return type
  }

  static func parseExpr(_ text: String) -> ExprSyntax {
    if let parsed = KoRegroupExprParser.parse(text) {
      return parsed
    }
    let source = "func _ko_return_wrap_expr_probe() { return \(text) }\n"
    let tree = Parser.parse(source: source)
    guard
      let funcDecl = tree.statements.first?.item.as(FunctionDeclSyntax.self),
      let body = funcDecl.body,
      let first = body.statements.first?.item.as(ReturnStmtSyntax.self),
      let expr = first.expression
    else {
      return ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier("nil")))
    }
    return expr
  }

  static func parseCodeBlockItem(_ text: String) -> CodeBlockItemSyntax {
    let source = "func _ko_return_wrap_stmt_probe() {\n\(text)\n}\n"
    let tree = Parser.parse(source: source)
    guard
      let funcDecl = tree.statements.first?.item.as(FunctionDeclSyntax.self),
      let body = funcDecl.body,
      let item = body.statements.first
    else {
      return CodeBlockItemSyntax(
        item: .stmt(StmtSyntax(ReturnStmtSyntax()))
      )
    }
    return item
  }
}
