import Foundation
import SwiftParser
import SwiftSyntax

enum KoReturnWrapCarrierCodegen {
  /// Temporary name for multi-statement carrier returns; avoid `holder` (common in app source).
  private static let retWrapName = "retWrap"

  static func render(_ plan: KoReturnWrapCarrierPlan) -> String {
    let optional = KoReturnWrapTypeAnalysis.isOptionalType(plan.payloadType)
    let kind = plan.isClass ? "class" : "struct"
    var lines = ["\(kind) \(plan.structName) {"]
    lines.append("    var \(plan.payloadProperty): \(plan.payloadType)")
    for slot in plan.extraProperties {
      let defaultLiteral = KoReturnWrapLiteralFactory.propertyDefaultLiteral(typeText: slot.typeText)
      lines.append("    var \(slot.key): \(slot.typeText) = \(defaultLiteral)")
    }
    lines.append("")
    if optional {
      lines.append("    init() {")
      lines.append("        self.\(plan.payloadProperty) = nil")
      lines.append("    }")
      lines.append("")
    }
    lines.append("    init(\(plan.payloadProperty): \(plan.payloadType)) {")
    lines.append("        self.\(plan.payloadProperty) = \(plan.payloadProperty)")
    lines.append("    }")
    lines.append("}")
    return lines.joined(separator: "\n")
  }

  static func wrap(
    _ inner: String,
    carrier: KoReturnWrapCarrierPlan,
    extraSlots: [KoReturnWrapExtraSlot],
    nilLiteralSource: KoReturnWrapExtraLiteralSource? = nil,
    outerIndent: String = "        ",
    useClosure: Bool
  ) -> KoReturnWrapCarrierWrapOutcome {
    let payloadExpr: String
    if KoReturnWrapTypeAnalysis.isNilLiteral(inner) {
      payloadExpr = KoReturnWrapTypeAnalysis.payloadExpression(inner, originalType: carrier.payloadType)
    } else {
      payloadExpr = inner
    }
    let isNil = KoReturnWrapTypeAnalysis.isNilLiteral(inner)
    let prop = carrier.payloadProperty
    let structName = carrier.structName
    let retWrap = retWrapName
    let bodyIndent = KoReturnWrapCodeBlockTrivia.bodyIndent(fromOuter: outerIndent)

    if extraSlots.isEmpty {
      if isNil {
        let lines = [
          "var \(retWrap) = \(structName)()",
          "\(retWrap).\(prop) = \(payloadExpr)",
          "return \(retWrap)",
        ]
        if useClosure {
          return .expression(closureBody(lines, outerIndent: outerIndent, bodyIndent: bodyIndent))
        }
        return .statements(lines)
      }
      return .expression("\(structName)(\(prop): \(payloadExpr))")
    }

    var lines: [String]
    if isNil {
      lines = [
        "var \(retWrap) = \(structName)()",
        "\(retWrap).\(prop) = \(payloadExpr)",
      ]
    } else {
      lines = ["var \(retWrap) = \(structName)(\(prop): \(payloadExpr))"]
    }
    for slot in extraSlots {
      lines.append("\(retWrap).\(slot.key) = \(slot.literal)")
    }
    lines.append("return \(retWrap)")
    if useClosure {
      return .expression(closureBody(lines, outerIndent: outerIndent, bodyIndent: bodyIndent))
    }
    return .statements(lines)
  }

  /// 兼容旧测试：默认闭包形式。
  static func wrapExpression(
    _ inner: String,
    carrier: KoReturnWrapCarrierPlan,
    extraSlots: [KoReturnWrapExtraSlot],
    nilLiteralSource: KoReturnWrapExtraLiteralSource? = nil,
    outerIndent: String = "        ",
    useClosure: Bool = true
  ) -> String {
    switch wrap(
      inner,
      carrier: carrier,
      extraSlots: extraSlots,
      nilLiteralSource: nilLiteralSource,
      outerIndent: outerIndent,
      useClosure: useClosure
    ) {
    case let .expression(text):
      return text
    case let .statements(lines):
      return lines.joined(separator: "\n")
    }
  }

  private static func closureBody(
    _ lines: [String],
    outerIndent: String,
    bodyIndent: String
  ) -> String {
    let inner = lines.map { bodyIndent + $0 }.joined(separator: "\n")
    return "{\n" + inner + "\n" + outerIndent + "}()"
  }
}

enum KoReturnWrapMethodRewriter {
  static func rewrite(
    source: String,
    plans: [KoReturnWrapPlan],
    fileName: String,
    appendLocalCarriers: Bool = false
  ) -> String? {
    let filePlans = plans.filter { $0.method.file == fileName }
    guard !filePlans.isEmpty else { return nil }
    let catalog = KoReturnWrapPlanCatalog.build(plans: filePlans)
    let file = KoSourceFile(
      url: URL(fileURLWithPath: fileName),
      relativePath: fileName,
      text: source
    )
    let tree = KoSyntaxParser.parse(file: file)
    let rewriter = MethodBodyRewriter(sourceFile: file, catalog: catalog)
    var text = rewriter.visit(tree).description
    if appendLocalCarriers {
      let carriers = carrierPlans(from: filePlans)
      if !carriers.isEmpty {
        text = appendCarriers(text, carriers: carriers)
      }
    }
    return text == source ? nil : text
  }

  private static func carrierPlans(from plans: [KoReturnWrapPlan]) -> [KoReturnWrapCarrierPlan] {
    var seen = Set<String>()
    var result: [KoReturnWrapCarrierPlan] = []
    for plan in plans {
      if case let .carrier(carrier, _, _) = plan.strategy, seen.insert(carrier.structName).inserted {
        result.append(carrier)
      }
    }
    return result
  }

  private static func appendCarriers(_ source: String, carriers: [KoReturnWrapCarrierPlan]) -> String {
    KoRegroupReturnWrapCarrierSync.appendCarriers(to: source, carriers: carriers)
  }

  private final class MethodBodyRewriter: KoSyntaxRewriterBase {
    private let catalog: [String: KoReturnWrapPlan]

    init(sourceFile: KoSourceFile, catalog: [String: KoReturnWrapPlan]) {
      self.catalog = catalog
      super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
      let name = node.name.text
      guard KoReturnWrapEligibility.isKoPrefixedMethodName(name) else { return super.visit(node) }
      let isStatic = node.modifiers.contains { $0.name.text == "static" }
      let key = KoReturnWrapPlanCatalog.key(name: name, isStatic: isStatic)
      guard let plan = catalog[key] else { return super.visit(node) }

      var updated = node
      switch plan.strategy {
      case let .voidToTyped(newType, literalSeed):
        updated = applyVoidToTyped(node, newType: newType, literalSeed: literalSeed)
      case let .collection(kind, extraSchemas, wrapSeed, _):
        guard let original = node.signature.returnClause?.type.trimmedDescription else { return super.visit(node) }
        updated = applyCollectionWrap(
          node,
          kind: kind,
          extraSchemas: extraSchemas,
          wrapSeed: wrapSeed,
          originalType: original
        )
      case let .carrier(carrier, wrapSeed, _):
        updated = applyCarrierWrap(node, carrier: carrier, wrapSeed: wrapSeed)
      }
      return DeclSyntax(updated)
    }

    private func applyVoidToTyped(
      _ node: FunctionDeclSyntax,
      newType: String,
      literalSeed: UInt64
    ) -> FunctionDeclSyntax {
      let returnClause = KoReturnWrapSyntaxFactory.makeReturnClause(typeText: newType)
      let signature = node.signature.with(\.returnClause, returnClause)
      guard let body = node.body else {
        return node.with(\.signature, signature)
      }
      let literalSource = KoReturnWrapVoidLiteralSource(returnType: newType, literalSeed: literalSeed)
      let bodyRewriter = VoidReturnStmtRewriter(literalSource: literalSource)
      let patched = bodyRewriter.visit(body)
      let newBody = appendTopLevelReturnIfNeeded(patched, literalSource: literalSource)
      return node.with(\.signature, signature).with(\.body, newBody)
    }

    private func applyCollectionWrap(
      _ node: FunctionDeclSyntax,
      kind: KoReturnWrapCollectionKind,
      extraSchemas: [KoReturnWrapExtraSchema],
      wrapSeed: UInt64,
      originalType: String
    ) -> FunctionDeclSyntax {
      let newType = KoReturnWrapLiteralFactory.wrappedReturnType(
        kind: kind,
        originalType: originalType,
        extraSchemas: extraSchemas
      )
      let returnClause = KoReturnWrapSyntaxFactory.makeReturnClause(typeText: newType)
      let signature = node.signature.with(\.returnClause, returnClause)
      guard let body = node.body else {
        return node.with(\.signature, signature)
      }
      let literalSource = KoReturnWrapExtraLiteralSource(seed: wrapSeed)
      let rewriter = CollectionWrapReturnRewriter(
        kind: kind,
        originalType: originalType,
        extraSchemas: extraSchemas,
        literalSource: literalSource
      )
      let patched = rewriter.visit(body)
      let newBody = wrapImplicitValueReturnIfNeeded(patched) { expr, _ in
        rewriter.wrapPayload(expr)
      }
      return node.with(\.signature, signature).with(\.body, newBody)
    }

    private func applyCarrierWrap(
      _ node: FunctionDeclSyntax,
      carrier: KoReturnWrapCarrierPlan,
      wrapSeed: UInt64
    ) -> FunctionDeclSyntax {
      let returnClause = KoReturnWrapSyntaxFactory.makeReturnClause(typeText: carrier.structName)
      let signature = node.signature.returnClause.map { _ in
        node.signature.with(\.returnClause, returnClause)
      } ?? node.signature.with(\.returnClause, returnClause)
      guard let body = node.body else {
        return node.with(\.signature, signature)
      }
      let literalSource = KoReturnWrapExtraLiteralSource(seed: wrapSeed)
      let rewriter = CarrierWrapReturnRewriter(
        carrier: carrier,
        literalSource: literalSource,
        styleSeed: wrapSeed
      )
      let patched = rewriter.visit(body)
      let newBody = wrapImplicitCarrierReturnIfNeeded(patched, rewriter: rewriter)
      return node.with(\.signature, signature).with(\.body, newBody)
    }

    private func wrapImplicitCarrierReturnIfNeeded(
      _ body: CodeBlockSyntax,
      rewriter: CarrierWrapReturnRewriter
    ) -> CodeBlockSyntax {
      guard let last = body.statements.last else { return body }
      if last.item.is(ReturnStmtSyntax.self) { return body }
      guard case let .expr(expr) = last.item else { return body }
      let outerIndent = KoReturnWrapCodeBlockTrivia.outerIndent(from: last.leadingTrivia)
      let outcome = rewriter.wrapOutcome(expr.trimmedDescription, outerIndent: outerIndent)
      var items = Array(body.statements.dropLast())
      items.append(
        contentsOf: rewriter.codeBlockItems(
          for: outcome,
          leadingTrivia: last.leadingTrivia,
          outerIndent: outerIndent
        )
      )
      return body.with(\.statements, CodeBlockItemListSyntax(items))
    }

    private func appendTopLevelReturnIfNeeded(
      _ body: CodeBlockSyntax,
      literalSource: KoReturnWrapVoidLiteralSource
    ) -> CodeBlockSyntax {
      if body.statements.last?.item.is(ReturnStmtSyntax.self) == true { return body }
      var items = Array(body.statements)
      let indent = body.statements.last?.leadingTrivia ?? Trivia(pieces: [.newlines(1), .spaces(8)])
      let literal = literalSource.nextLiteral()
      items.append(
        CodeBlockItemSyntax(
          leadingTrivia: indent,
          item: .stmt(
            StmtSyntax(
              ReturnStmtSyntax(
                returnKeyword: .keyword(.return, trailingTrivia: .space),
                expression: KoReturnWrapSyntaxFactory.parseExpr(literal)
              )
            )
          )
        )
      )
      return body.with(\.statements, CodeBlockItemListSyntax(items))
    }

    private func wrapImplicitValueReturnIfNeeded(
      _ body: CodeBlockSyntax,
      wrapExpression: (String, String) -> String
    ) -> CodeBlockSyntax {
      guard let last = body.statements.last else { return body }
      if last.item.is(ReturnStmtSyntax.self) { return body }
      guard case let .expr(expr) = last.item else { return body }
      let outerIndent = KoReturnWrapCodeBlockTrivia.outerIndent(from: last.leadingTrivia)
      let wrapped = wrapExpression(expr.trimmedDescription, outerIndent)
      var items = Array(body.statements.dropLast())
      let indent = last.leadingTrivia
      items.append(
        CodeBlockItemSyntax(
          leadingTrivia: indent,
          item: .stmt(
            StmtSyntax(
              ReturnStmtSyntax(
                returnKeyword: .keyword(.return, trailingTrivia: .space),
                expression: KoReturnWrapSyntaxFactory.parseExpr(wrapped)
              )
            )
          )
        )
      )
      return body.with(\.statements, CodeBlockItemListSyntax(items))
    }
  }

  private class ReturnPathScopeTracker: SyntaxRewriter {
    var closureDepth = 0
    var nestedFunctionDepth = 0

    override func visit(_ node: ClosureExprSyntax) -> ExprSyntax {
      closureDepth += 1
      let result = super.visit(node)
      closureDepth -= 1
      return result
    }

    override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
      nestedFunctionDepth += 1
      let result = super.visit(node)
      nestedFunctionDepth -= 1
      return result
    }

    var isInsideNestedReturnScope: Bool {
      closureDepth > 0 || nestedFunctionDepth > 0
    }
  }

  private final class VoidReturnStmtRewriter: ReturnPathScopeTracker {
    private let literalSource: KoReturnWrapVoidLiteralSource

    init(literalSource: KoReturnWrapVoidLiteralSource) {
      self.literalSource = literalSource
      super.init(viewMode: .sourceAccurate)
    }

    override func visit(_ node: CodeBlockSyntax) -> CodeBlockSyntax {
      let visited = super.visit(node)
      guard !isInsideNestedReturnScope else { return visited }
      var items = Array(visited.statements)
      guard !items.isEmpty else { return visited }
      var index = 0
      while index < items.count {
        guard case let .stmt(stmt) = items[index].item,
              let ret = stmt.as(ReturnStmtSyntax.self) else {
          index += 1
          continue
        }
        let literal = literalSource.nextLiteral()
        let literalExpr = KoReturnWrapSyntaxFactory.parseExpr(literal)
        let newRet = ret
          .with(\.returnKeyword, ret.returnKeyword.with(\.trailingTrivia, .space))
          .with(\.expression, literalExpr)

        if let voidExpr = ret.expression {
          // Void 方法里的 `return <voidExpr>`（常见 ai-refactor：`return ({ () -> Void in ... })()`）
          // 升格为有返回值时，先保留副作用调用，再补 typed literal。
          let sideEffect = items[index].with(\.item, .expr(voidExpr))
          items[index] = sideEffect
          let returnItem = CodeBlockItemSyntax(
            leadingTrivia: items[index].leadingTrivia,
            item: .stmt(StmtSyntax(newRet))
          )
          items.insert(returnItem, at: index + 1)
          if index > 0 {
            items[index - 1] = Self.ensureTrailingNewline(items[index - 1])
            items[index] = items[index].with(
              \.leadingTrivia,
              KoReturnWrapCodeBlockTrivia.syncStatementLeadingTrivia(
                items[index].leadingTrivia,
                anchor: items[index - 1].leadingTrivia
              )
            )
          }
          items[index] = Self.ensureTrailingNewline(items[index])
          items[index + 1] = items[index + 1].with(
            \.leadingTrivia,
            KoReturnWrapCodeBlockTrivia.syncStatementLeadingTrivia(
              items[index + 1].leadingTrivia,
              anchor: items[index].leadingTrivia
            )
          )
          index += 2
          continue
        }

        items[index] = items[index].with(\.item, .stmt(StmtSyntax(newRet)))
        if index > 0 {
          items[index - 1] = Self.ensureTrailingNewline(items[index - 1])
          items[index] = items[index].with(
            \.leadingTrivia,
            KoReturnWrapCodeBlockTrivia.syncStatementLeadingTrivia(
              items[index].leadingTrivia,
              anchor: items[index - 1].leadingTrivia
            )
          )
        }
        index += 1
      }
      return visited.with(\.statements, CodeBlockItemListSyntax(items))
    }

    private static func ensureTrailingNewline(_ item: CodeBlockItemSyntax) -> CodeBlockItemSyntax {
      if item.trailingTrivia.pieces.contains(where: { if case .newlines = $0 { return true }; return false }) {
        return item
      }
      return item.with(\.trailingTrivia, item.trailingTrivia + Trivia(pieces: [.newlines(1)]))
    }
  }

  private final class CollectionWrapReturnRewriter: ReturnPathScopeTracker {
    private let kind: KoReturnWrapCollectionKind
    private let originalType: String
    private let extraSchemas: [KoReturnWrapExtraSchema]
    private let literalSource: KoReturnWrapExtraLiteralSource

    init(
      kind: KoReturnWrapCollectionKind,
      originalType: String,
      extraSchemas: [KoReturnWrapExtraSchema],
      literalSource: KoReturnWrapExtraLiteralSource
    ) {
      self.kind = kind
      self.originalType = originalType
      self.extraSchemas = extraSchemas
      self.literalSource = literalSource
      super.init(viewMode: .sourceAccurate)
    }

    func wrapPayload(_ exprText: String) -> String {
      let extras = literalSource.slots(from: extraSchemas)
      return KoReturnWrapLiteralFactory.wrapExpression(
        exprText,
        kind: kind,
        originalType: originalType,
        extras: extras
      )
    }

    override func visit(_ node: ReturnStmtSyntax) -> StmtSyntax {
      if isInsideNestedReturnScope { return super.visit(node) }
      guard let expr = node.expression else { return super.visit(node) }
      let wrapped = wrapPayload(expr.trimmedDescription)
      return StmtSyntax(node.with(\.expression, KoReturnWrapSyntaxFactory.parseExpr(wrapped)))
    }
  }

  private final class CarrierWrapReturnRewriter: ReturnPathScopeTracker {
    private let carrier: KoReturnWrapCarrierPlan
    private let literalSource: KoReturnWrapExtraLiteralSource
    private var styleRng: KoSeededRNG
    private var currentOuterIndent = "        "

    init(
      carrier: KoReturnWrapCarrierPlan,
      literalSource: KoReturnWrapExtraLiteralSource,
      styleSeed: UInt64
    ) {
      self.carrier = carrier
      self.literalSource = literalSource
      self.styleRng = KoSeededRNG(seed: styleSeed)
      super.init(viewMode: .sourceAccurate)
    }

    func wrapOutcome(_ exprText: String, outerIndent: String) -> KoReturnWrapCarrierWrapOutcome {
      let useClosure = styleRng.chance(50)
      let extras = literalSource.slots(from: carrier.extraProperties)
      return KoReturnWrapCarrierCodegen.wrap(
        exprText,
        carrier: carrier,
        extraSlots: extras,
        nilLiteralSource: literalSource,
        outerIndent: outerIndent,
        useClosure: useClosure
      )
    }

    private func processCarrierReturnItems(_ statements: CodeBlockItemListSyntax) -> [CodeBlockItemSyntax] {
      var items: [CodeBlockItemSyntax] = []
      for item in statements {
        let visited = super.visit(item)
        if let replaced = replaceCarrierReturn(visited) {
          items.append(contentsOf: replaced)
        } else {
          items.append(visited)
        }
      }
      return items
    }

    override func visit(_ node: CodeBlockSyntax) -> CodeBlockSyntax {
      guard !isInsideNestedReturnScope else { return super.visit(node) }
      let items = processCarrierReturnItems(node.statements)
      return node.with(\.statements, CodeBlockItemListSyntax(items))
    }

    override func visit(_ node: SwitchCaseSyntax) -> SwitchCaseSyntax {
      guard !isInsideNestedReturnScope else { return super.visit(node) }
      let items = processCarrierReturnItems(node.statements)
      return node.with(\.statements, CodeBlockItemListSyntax(items))
    }

    private func replaceCarrierReturn(_ item: CodeBlockItemSyntax) -> [CodeBlockItemSyntax]? {
      guard case let .stmt(stmt) = item.item,
            let ret = stmt.as(ReturnStmtSyntax.self),
            let expr = ret.expression else { return nil }
      if expr.trimmedDescription.hasPrefix(carrier.structName) { return nil }
      let outerIndent = KoReturnWrapCodeBlockTrivia.outerIndent(from: item.leadingTrivia)
      let outcome = wrapOutcome(expr.trimmedDescription, outerIndent: outerIndent)
      return codeBlockItems(for: outcome, leadingTrivia: item.leadingTrivia, outerIndent: outerIndent)
    }

    func codeBlockItems(
      for outcome: KoReturnWrapCarrierWrapOutcome,
      leadingTrivia: Trivia,
      outerIndent: String
    ) -> [CodeBlockItemSyntax] {
      switch outcome {
      case let .expression(text):
        let ret = ReturnStmtSyntax(
          returnKeyword: .keyword(.return, trailingTrivia: .space),
          expression: KoReturnWrapSyntaxFactory.parseExpr(text)
        )
        return [
          CodeBlockItemSyntax(leadingTrivia: leadingTrivia, item: .stmt(StmtSyntax(ret))),
        ]
      case let .statements(lines):
        return KoReturnWrapCodeBlockTrivia.codeBlockItems(
          lines: lines,
          leadingTrivia: leadingTrivia,
          outerIndent: outerIndent
        )
      }
    }
  }
}
