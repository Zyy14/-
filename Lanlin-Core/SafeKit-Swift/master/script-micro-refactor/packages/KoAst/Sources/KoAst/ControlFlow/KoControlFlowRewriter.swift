import SwiftSyntax

final class KoControlFlowRewriter: KoSyntaxRewriterBase {
    private let plansByKey: [String: KoControlFlowPlan]

    init(sourceFile: KoSourceFile, plans: [KoControlFlowPlan]) {
        self.plansByKey = Dictionary(uniqueKeysWithValues: plans.map { ($0.site.lookupKey, $0) })
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: CodeBlockItemListSyntax) -> CodeBlockItemListSyntax {
        var items: [CodeBlockItemSyntax] = []
        let sourceItems = Array(node)
        var index = 0

        while index < sourceItems.count {
            let item = sourceItems[index]

            if KoControlFlowSafety.isTransformedItem(item) {
                appendVisited(item, to: &items)
                index += 1
                continue
            }

            if let plan = planFor(item: item),
               let replacement = KoControlFlowPatternApply.rewrite(
                   plan: plan,
                   statementLeadingTrivia: item.leadingTrivia,
                   carrierLookupSource: sourceFile.text
               )
            {
                items.append(contentsOf: replacement)
                index += KoControlFlowPatternApply.consumedBlockItemCount(plan: plan)
                continue
            }

            appendVisited(item, to: &items)
            index += 1
        }

        return CodeBlockItemListSyntax(items)
    }

    private func planFor(item: CodeBlockItemSyntax) -> KoControlFlowPlan? {
        let offset: Int?
        if let ifExpr = KoControlFlowSyntaxExtract.ifExpr(from: item) {
            offset = ifExpr.positionAfterSkippingLeadingTrivia.utf8Offset
        } else if let guardStmt = KoControlFlowSyntaxExtract.guardStmt(from: item) {
            offset = guardStmt.positionAfterSkippingLeadingTrivia.utf8Offset
        } else if let switchExpr = KoControlFlowSyntaxExtract.switchExpr(from: item) {
            offset = switchExpr.positionAfterSkippingLeadingTrivia.utf8Offset
        } else {
            offset = nil
        }
        guard let offset else { return nil }
        let key = "\(sourceFile.relativePath):\(offset)"
        return plansByKey[key]
    }

    private func appendVisited(_ item: CodeBlockItemSyntax, to items: inout [CodeBlockItemSyntax]) {
        let visited = super.visit(item)
        if let visitedItem = visited.as(CodeBlockItemSyntax.self) {
            items.append(visitedItem)
        }
    }
}

enum KoControlFlowApplicator {
    static func apply(file: KoSourceFile, plans: [KoControlFlowPlan]) -> String? {
        guard !plans.isEmpty else { return nil }
        let filePlans = plans.filter { $0.site.filePath == file.relativePath }
        guard !filePlans.isEmpty else { return nil }

        var text = file.text
        let sorted = filePlans.sorted { $0.site.utf8Offset > $1.site.utf8Offset }

        for plan in sorted {
            let baseIndent = leadingColumnPrefix(in: text, at: plan.site.utf8Offset)
            guard let replacement = KoControlFlowPatternApply.rewriteSource(
                plan: plan,
                baseIndent: baseIndent,
                omitFirstLineBaseIndent: true,
                carrierLookupSource: text
            ) else { return nil }

            let range = plan.site.replacementUtf8Range(for: plan.patternID)
            guard let next = replaceUTF8Range(text, range: range, with: replacement) else { return nil }
            text = next
        }

        guard text != file.text else { return nil }
        let formatted = KoSwiftSourceFormatter.formatRunnerBaseline(text)
        guard KoControlFlowSafety.validatesAsFile(formatted) else { return nil }
        return formatted
    }

    /// 取语句起始列的水平缩进（`utf8Offset` 不含 leading trivia）。
    static func leadingColumnPrefix(in source: String, at utf8Offset: Int) -> String {
        guard utf8Offset > 0, utf8Offset <= source.utf8.count else { return "" }
        let bytes = Array(source.utf8)
        var lineStart = 0
        for index in 0..<utf8Offset {
            if bytes[index] == UInt8(ascii: "\n") {
                lineStart = index + 1
            }
        }
        guard lineStart < utf8Offset else { return "" }
        return String(decoding: bytes[lineStart..<utf8Offset], as: UTF8.self)
    }

    private static func replaceUTF8Range(_ source: String, range: Range<Int>, with replacement: String) -> String? {
        guard range.lowerBound >= 0,
              range.upperBound <= source.utf8.count,
              range.lowerBound <= range.upperBound
        else { return nil }
        var bytes = Array(source.utf8)
        bytes.replaceSubrange(range, with: Array(replacement.utf8))
        return String(decoding: bytes, as: UTF8.self)
    }
}
