import Foundation
import SwiftParser
import SwiftSyntax

enum KoVoidMergeDeclRewriter {
  static func rewrite(source: String, plans: [KoVoidMergePlan], fileName: String) -> String? {
    guard !plans.isEmpty else { return nil }
    let file = KoSourceFile(
      url: URL(fileURLWithPath: fileName),
      relativePath: fileName,
      text: source
    )
    let tree = KoSyntaxParser.parse(file: file)
    let rewriter = DeclRewriter(sourceFile: file, plans: plans)
    let text = rewriter.visit(tree).description
    return text == source ? nil : text
  }

  private final class DeclRewriter: KoSyntaxRewriterBase {
    private let plans: [KoVoidMergePlan]
    private var extensionStack: [String] = []
    private var containerStack: [String] = []

    init(sourceFile: KoSourceFile, plans: [KoVoidMergePlan]) {
      self.plans = plans
      super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: ClassDeclSyntax) -> DeclSyntax {
      containerStack.append(node.name.text)
      let result = super.visit(node)
      _ = containerStack.popLast()
      return result
    }

    override func visit(_ node: StructDeclSyntax) -> DeclSyntax {
      containerStack.append(node.name.text)
      let result = super.visit(node)
      _ = containerStack.popLast()
      return result
    }

    override func visit(_ node: ExtensionDeclSyntax) -> DeclSyntax {
      extensionStack.append(node.extendedType.trimmedDescription)
      let result = super.visit(node)
      _ = extensionStack.popLast()
      return result
    }

    override func visit(_ node: MemberBlockSyntax) -> MemberBlockSyntax {
      let visited = super.visit(node)
      let extendedType = extensionStack.last ?? containerStack.last
      let rewritten = rewriteMembers(visited, extendedType: extendedType)
      return rewritten
    }

    private func rewriteMembers(
      _ block: MemberBlockSyntax,
      extendedType: String?
    ) -> MemberBlockSyntax {
      let relevantPlans = plans.filter { $0.extendedType == extendedType }
      guard !relevantPlans.isEmpty else { return block }

      let currentFile = sourceFile.relativePath
      var removeKeys = Set<String>()
      for plan in relevantPlans {
        for branch in plan.branches where branch.sourceFile == currentFile {
          removeKeys.insert(plan.methodKey(for: branch.originalMethodName))
        }
      }

      var firstIndexByPlan: [String: Int] = [:]
      var kept: [(originalIndex: Int, member: MemberBlockItemSyntax)] = []
      let members = Array(block.members)
      for (index, member) in members.enumerated() {
        guard let funcDecl = member.decl.as(FunctionDeclSyntax.self) else {
          kept.append((index, member))
          continue
        }
        let name = funcDecl.name.text
        let isStatic = Self.isStatic(funcDecl)
        let key = KoVoidMergePlanCatalog.key(name: name, isStatic: isStatic)
        if removeKeys.contains(key) {
          for plan in relevantPlans where plan.isStatic == isStatic {
            guard plan.branches.contains(where: {
              $0.originalMethodName == name && $0.sourceFile == currentFile
            }) else { continue }
            let existing = firstIndexByPlan[plan.mergedMethodName] ?? index
            firstIndexByPlan[plan.mergedMethodName] = min(existing, index)
          }
          continue
        }
        kept.append((index, member))
      }

      var result = kept.map(\.member)
      let insertPlans = relevantPlans.filter { $0.insertFile == currentFile }
      let orderedPlans = insertPlans.sorted {
          (firstIndexByPlan[$0.mergedMethodName] ?? Int.max)
            > (firstIndexByPlan[$1.mergedMethodName] ?? Int.max)
        }

      for plan in orderedPlans {
        let insertIndex: Int
        if let originalIndex = firstIndexByPlan[plan.mergedMethodName] {
          insertIndex = kept.firstIndex { $0.originalIndex >= originalIndex } ?? result.count
        } else {
          insertIndex = result.count
        }
        let rendered = KoVoidMergeCodeGen.renderMethod(plan)
        let funcDecl = Self.parseFunctionDecl(rendered)
        let member = MemberBlockItemSyntax(
          leadingTrivia: .newlines(1),
          decl: DeclSyntax(funcDecl),
          trailingTrivia: .newlines(1)
        )
        result.insert(member, at: insertIndex)
      }

      if removeKeys.isEmpty, orderedPlans.isEmpty { return block }
      return block.with(\.members, MemberBlockItemListSyntax(result))
    }

    private static func isStatic(_ node: FunctionDeclSyntax) -> Bool {
      node.modifiers.contains { $0.name.text == "static" || $0.name.text == "class" }
    }

    private static func parseFunctionDecl(_ text: String) -> FunctionDeclSyntax {
      let source = "struct KoVoidMergeParseProbe {\n\(text)\n}\n"
      let tree = Parser.parse(source: source)
      guard
        let structDecl = tree.statements.first?.item.as(StructDeclSyntax.self),
        let member = structDecl.memberBlock.members.first?.decl.as(FunctionDeclSyntax.self)
      else {
        return FunctionDeclSyntax(
          name: .identifier("_ko_void_merge_fallback"),
          signature: FunctionSignatureSyntax(parameterClause: FunctionParameterClauseSyntax(parameters: []))
        )
      }
      return member
    }
  }
}

private extension SyntaxProtocol {
  var trimmedDescription: String {
    description.trimmingCharacters(in: .whitespacesAndNewlines)
  }
}
