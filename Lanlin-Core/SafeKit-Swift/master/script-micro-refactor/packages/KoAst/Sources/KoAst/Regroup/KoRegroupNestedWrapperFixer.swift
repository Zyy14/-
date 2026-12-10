import Foundation
import SwiftSyntax

/// 修复 AST 解析包装误插入的 `struct _W` / `struct _ko_wrap`（仅含单个成员时提升到外层）。
enum KoRegroupNestedWrapperFixer {
    private static let wrapperNames: Set<String> = ["_W", "_ko_wrap"]

    static func repair(_ source: String) -> String {
        guard source.contains("struct _W") || source.contains("struct _ko_wrap") else { return source }
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoRepair.swift"),
            relativePath: "KoRepair.swift",
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = Rewriter()
        return rewriter.visit(tree).description
    }

    private final class Rewriter: SyntaxRewriter {
        override func visit(_ node: MemberBlockItemListSyntax) -> MemberBlockItemListSyntax {
            var items = Array(node)
            var changed = false
            var index = 0
            while index < items.count {
                if let nested = items[index].decl.as(StructDeclSyntax.self),
                   KoRegroupNestedWrapperFixer.wrapperNames.contains(nested.name.text)
                {
                    let inner = Array(nested.memberBlock.members)
                    if !inner.isEmpty {
                        items.remove(at: index)
                        items.insert(contentsOf: inner, at: index)
                        index += inner.count
                        changed = true
                        continue
                    }
                }
                index += 1
            }
            guard changed else { return node }
            return MemberBlockItemListSyntax(items)
        }
    }
}
