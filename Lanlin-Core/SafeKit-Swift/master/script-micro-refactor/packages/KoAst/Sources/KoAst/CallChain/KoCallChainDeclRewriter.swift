import Foundation
import SwiftParser
import SwiftSyntax

enum KoCallChainDeclRewriter {
  static func rewrite(source: String, plans: [KoCallChainPlan], fileName: String) -> String? {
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
    private let plansByParent: [String: KoCallChainPlan]
    private var extensionStack: [String] = []
    private var containerStack: [String] = []

    init(sourceFile: KoSourceFile, plans: [KoCallChainPlan]) {
      self.plansByParent = Dictionary(uniqueKeysWithValues: plans.map { ($0.parentMethodName, $0) })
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

    override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
      guard let plan = plansByParent[node.name.text],
            plan.file == sourceFile.relativePath,
            plan.extendedType == (extensionStack.last ?? containerStack.last),
            var body = node.body else {
        return super.visit(node)
      }

      let items = Array(body.statements)
      var newItems: [CodeBlockItemSyntax] = []
      for index in items.indices {
        if index == plan.statementRange.lowerBound {
          let anchor = items[index]
          newItems.append(
            Self.makeCallItem(
              KoCallChainCodeGen.callText(plan.helperMethodName),
              leadingTrivia: anchor.leadingTrivia
            )
          )
        }
        if plan.statementRange.contains(index) {
          continue
        }
        newItems.append(items[index])
      }

      body = body.with(\.statements, CodeBlockItemListSyntax(newItems))
      return DeclSyntax(node.with(\.body, body))
    }

    override func visit(_ node: MemberBlockSyntax) -> MemberBlockSyntax {
      let visited = super.visit(node)
      let extendedType = extensionStack.last ?? containerStack.last
      let relevant = plansByParent.values.filter {
        $0.file == sourceFile.relativePath && $0.extendedType == extendedType
      }
      guard !relevant.isEmpty else { return visited }

      var members = Array(visited.members)
      let sortedPlans = relevant.sorted { lhs, rhs in
        let lhsIndex = members.firstIndex(where: {
          $0.decl.as(FunctionDeclSyntax.self)?.name.text == lhs.parentMethodName
        }) ?? Int.max
        let rhsIndex = members.firstIndex(where: {
          $0.decl.as(FunctionDeclSyntax.self)?.name.text == rhs.parentMethodName
        }) ?? Int.max
        return lhsIndex > rhsIndex
      }
      for plan in sortedPlans {
        guard let parentIndex = members.firstIndex(where: {
          guard let funcDecl = $0.decl.as(FunctionDeclSyntax.self) else { return false }
          return funcDecl.name.text == plan.parentMethodName
        }) else { continue }

        let rendered = KoCallChainCodeGen.renderHelper(
          plan,
          bodyIndent: Self.memberIndent(from: members[parentIndex])
        )
        let separatorTrivia = Self.separatorLeadingTrivia(
          members: members,
          insertIndex: parentIndex + 1
        )
        let funcDecl = Self.parseFunctionDecl(rendered)
          .with(\.leadingTrivia, separatorTrivia)
        let helperMember = MemberBlockItemSyntax(
          leadingTrivia: Trivia(),
          decl: DeclSyntax(funcDecl),
          trailingTrivia: Trivia()
        )
        members.insert(helperMember, at: parentIndex + 1)
      }

      return visited.with(\.members, MemberBlockItemListSyntax(members))
    }

    private static func makeCallItem(_ callText: String, leadingTrivia: Trivia) -> CodeBlockItemSyntax {
      let source = "struct __KoCallChainParse {\nfunc __tmp() {\n\(callText)\n}\n}"
      let tree = Parser.parse(source: source)
      guard let structDecl = tree.statements.first?.item.as(StructDeclSyntax.self),
            let funcDecl = structDecl.memberBlock.members.first?.decl.as(FunctionDeclSyntax.self),
            let item = funcDecl.body?.statements.first else {
        fatalError("KoCallChainDeclRewriter: failed to parse call item")
      }
      return item.with(\.leadingTrivia, leadingTrivia)
    }

    private static func memberLeadingTrivia(from member: MemberBlockItemSyntax) -> Trivia {
      var pieces = member.leadingTrivia.pieces
      if let funcDecl = member.decl.as(FunctionDeclSyntax.self) {
        pieces.append(contentsOf: funcDecl.leadingTrivia.pieces)
      }
      return Trivia(pieces: pieces)
    }

    /// 与相邻 member 之间保持单行空行：沿用 insertIndex 处 member 的分隔 trivia。
    private static func separatorLeadingTrivia(
      members: [MemberBlockItemSyntax],
      insertIndex: Int
    ) -> Trivia {
      if insertIndex < members.count {
        return normalizedSeparatorTrivia(from: members[insertIndex])
      }
      if insertIndex > 0 {
        return normalizedSeparatorTrivia(from: members[insertIndex - 1])
      }
      return Trivia(pieces: [.newlines(1), .spaces(4)])
    }

    private static func normalizedSeparatorTrivia(from member: MemberBlockItemSyntax) -> Trivia {
      let combined = memberLeadingTrivia(from: member)
      let indent = KoReturnWrapCodeBlockTrivia.indentSpaceCount(from: combined)
      // 父方法 `}` 行末已有一个换行；此处再补 `\n` + indent，视觉上保留单行空行。
      var pieces: [TriviaPiece] = [.newlines(1), .newlines(1)]
      if indent > 0 {
        pieces.append(.spaces(indent))
      }
      return Trivia(pieces: pieces)
    }

    private static func memberIndent(from member: MemberBlockItemSyntax) -> String {
      KoReturnWrapCodeBlockTrivia.outerIndent(from: memberLeadingTrivia(from: member), defaultSpaces: 4)
    }

    private static func parseFunctionDecl(_ source: String) -> FunctionDeclSyntax {
      let wrapped = "struct __KoCallChainParse {\n" + source + "\n}"
      let tree = Parser.parse(source: wrapped)
      guard let structDecl = tree.statements.first?.item.as(StructDeclSyntax.self),
            let member = structDecl.memberBlock.members.first?.decl.as(FunctionDeclSyntax.self) else {
        fatalError("KoCallChainDeclRewriter: failed to parse helper decl")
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
