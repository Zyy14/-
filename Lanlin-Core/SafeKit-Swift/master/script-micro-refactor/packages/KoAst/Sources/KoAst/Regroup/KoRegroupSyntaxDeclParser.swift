import Foundation
import SwiftParser
import SwiftSyntax

/// 将短 Swift 片段解析为语法节点（regroup 容器 / facade 插入用）。
enum KoRegroupSyntaxDeclParser {
    static func parseMembers(_ text: String) -> [MemberBlockItemSyntax] {
        let wrapped = "struct _ko_wrap {\n\(text)\n}"
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoWrap.swift"),
            relativePath: "KoWrap.swift",
            text: wrapped
        )
        let tree = KoSyntaxParser.parse(file: file)
        guard let structDecl = tree.statements.first?.item.as(StructDeclSyntax.self) else { return [] }
        return flattenWrapMembers(structDecl.memberBlock.members)
    }

    private static func flattenWrapMembers(_ members: MemberBlockItemListSyntax) -> [MemberBlockItemSyntax] {
        members.flatMap { member -> [MemberBlockItemSyntax] in
            if let nested = member.decl.as(StructDeclSyntax.self),
               nested.name.text == "_W" || nested.name.text == "_ko_wrap"
            {
                return Array(nested.memberBlock.members)
            }
            return [member]
        }
    }

    static func parseMemberDecl(_ text: String) -> MemberBlockItemSyntax? {
        let wrapped = "struct _ko_wrap {\n\(text)\n}"
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoWrap.swift"),
            relativePath: "KoWrap.swift",
            text: wrapped
        )
        let tree = KoSyntaxParser.parse(file: file)
        guard let structDecl = tree.statements.first?.item.as(StructDeclSyntax.self),
              let member = structDecl.memberBlock.members.first
        else { return nil }
        return member
    }

    static func parseStatement(_ text: String) -> CodeBlockItemSyntax? {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }
        let wrapped = "func _ko_stmt() {\n\(trimmed)\n}"
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoWrap.swift"),
            relativePath: "KoWrap.swift",
            text: wrapped
        )
        let tree = KoSyntaxParser.parse(file: file)
        guard let funcDecl = tree.statements.first?.item.as(FunctionDeclSyntax.self),
              let body = funcDecl.body
        else { return nil }
        return body.statements.first
    }

    static func parseFunctionDecl(
        signature: String,
        bodyLines: [String],
        staticKeyword: Bool = false,
        availabilityAttributes: [String] = []
    ) -> FunctionDeclSyntax? {
        let body = bodyLines.map { "        \($0)" }.joined(separator: "\n")
        let staticPrefix = staticKeyword ? "static " : ""
        let wrapped = """
        struct _ko_wrap {
            \(staticPrefix)func \(signature) {
        \(body)
            }
        }
        """
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoWrap.swift"),
            relativePath: "KoWrap.swift",
            text: wrapped
        )
        let tree = KoSyntaxParser.parse(file: file)
        guard let structDecl = tree.statements.first?.item.as(StructDeclSyntax.self) else { return nil }
        let members = flattenWrapMembers(structDecl.memberBlock.members)
        return members.first?.decl.as(FunctionDeclSyntax.self)
    }
}
