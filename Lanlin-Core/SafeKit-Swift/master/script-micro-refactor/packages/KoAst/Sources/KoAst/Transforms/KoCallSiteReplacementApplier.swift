import Foundation
import SwiftParser
import SwiftSyntax

/// 历史 UTF-8 偏移贴片（仅 `use_syntax_call_sync == false` 时由 `KoCallSiteSyncPass` 使用）。
enum KoCallSiteReplacementApplier {
    static func apply(catalog: KoCallSitePlanCatalog, to source: String, file: KoSourceFile) -> String {
        if KoAstConfig.shared.callSiteV2.useSyntaxCallSync {
            return KoCallSiteSyntaxSyncApplier.apply(catalog: catalog, to: source, file: file).text
        }
        let fileForParse = KoSourceFile(url: file.url, relativePath: file.relativePath, text: source)
        let tree = KoSyntaxParser.parse(file: fileForParse)
        let converter = SourceLocationConverter(fileName: file.relativePath, tree: tree)
        let collector = Collector(catalog: catalog, converter: converter, source: source)
        collector.walk(tree)
        guard !collector.replacements.isEmpty else { return source }

        var utf8 = Array(source.utf8)
        for item in collector.replacements.sorted(by: { $0.offset > $1.offset }) {
            guard item.offset >= 0, item.offset + item.length <= utf8.count else { continue }
            let existing = String(decoding: utf8[item.offset..<(item.offset + item.length)], as: UTF8.self)
            guard existing == item.expectedNeedle else { continue }
            utf8.replaceSubrange(item.offset..<(item.offset + item.length), with: Array(item.text.utf8))
        }
        return String(decoding: utf8, as: UTF8.self)
    }

    private struct Replacement {
        let offset: Int
        let length: Int
        let expectedNeedle: String
        let text: String
    }

    private final class Collector: SyntaxVisitor {
        private let catalog: KoCallSitePlanCatalog
        private let converter: SourceLocationConverter
        private let source: String
        fileprivate var replacements: [Replacement] = []

        init(catalog: KoCallSitePlanCatalog, converter: SourceLocationConverter, source: String) {
            self.catalog = catalog
            self.converter = converter
            self.source = source
            super.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
            syncCallIfNeeded(node)
            return .visitChildren
        }

        private func syncCallIfNeeded(_ node: FunctionCallExprSyntax) {
            guard let methodName = KoParamCallMatcher.methodName(from: node.calledExpression),
                  KoParamCallRewriteGuard.mayRewrite(methodName: methodName, node: node),
                  let plan = catalog.plan(for: node, methodName: methodName)
            else {
                return
            }
            if KoParamCallRewriteGuard.isCompleteParameterForward(node, plan: plan) {
                return
            }
            let regularCount = plan.params.filter { !$0.isClosure }.count
            let filledSlots = node.arguments.count + (node.trailingClosure != nil ? 1 : 0)
            let arityMismatch = filledSlots != regularCount
            let needsSync = KoParamCallArgumentBuilder.callNeedsSync(node, plan: plan)
                || filledSlots < regularCount
                || (arityMismatch && regularCount > 0)
            guard needsSync else { return }
            let replacement: ExprSyntax
            if plan.mode == .syncSignature {
                switch KoArgumentMapper.mapSyncCall(node, plan: plan) {
                case .unchanged:
                    return
                case .rewritten(let rewritten):
                    replacement = ExprSyntax(rewritten)
                case .failed:
                    if KoAstConfig.shared.callSiteV2.disableLegacyCallFallback { return }
                    replacement = ExprSyntax(KoParamCallArgumentBuilder.rewriteCall(node, plan: plan))
                }
            } else {
                replacement = ExprSyntax(KoParamCallArgumentBuilder.rewriteCall(node, plan: plan))
            }
            appendReplacement(node: node, rewritten: replacement)
        }

        override func visit(_ node: MemberAccessExprSyntax) -> SyntaxVisitorContinueKind {
            if let call = node.parent?.as(FunctionCallExprSyntax.self),
               call.calledExpression == ExprSyntax(node)
            {
                return .visitChildren
            }
            guard let methodName = KoParamCallMatcher.methodName(from: ExprSyntax(node)),
                  node.declName.baseName.text == methodName,
                  KoParamCallRewriteGuard.mayRewrite(methodName: methodName, memberAccess: node),
                  catalog.planForImplicitCall(node, methodName: methodName) != nil
            else {
                return .visitChildren
            }
            appendReplacement(node: node, text: node.description + "()")
            return .skipChildren
        }

        private func appendReplacement<Node: SyntaxProtocol>(node: Node, rewritten: ExprSyntax) {
            appendReplacement(node: node, text: rewritten.description)
        }

        private func appendReplacement<Node: SyntaxProtocol>(node: Node, text: String) {
            let text = KoSwiftSourceFormatter.collapseExcessiveBlankLines(text)
            guard text != node.description else { return }
            if let byte = KoCallSiteReplacementApplier.byteRange(of: node, converter: converter) {
                let utf8 = Array(source.utf8)
                let matched = String(decoding: utf8[byte], as: UTF8.self)
                guard KoCallSiteReplacementApplier.isReasonableReplacement(matched: matched, text: text) else {
                    return
                }
                replacements.append(
                    Replacement(
                        offset: byte.lowerBound,
                        length: byte.count,
                        expectedNeedle: matched,
                        text: text
                    )
                )
                return
            }
            let needle = node.description
            let hint = node.startLocation(converter: converter, afterLeadingTrivia: true).offset
            let startLine = node.startLocation(converter: converter, afterLeadingTrivia: true).line
            let methodName = (node as? FunctionCallExprSyntax).flatMap {
                KoParamCallMatcher.methodName(from: $0.calledExpression)
            }
            let needles = KoCallSiteReplacementApplier.callNeedleCandidates(
                full: needle,
                methodName: methodName
            )
            let range: Range<Int>? = {
                for candidate in needles {
                    if let resolved = KoCallSiteReplacementApplier.resolveTextRange(
                        needle: candidate,
                        in: source,
                        node: node,
                        converter: converter,
                        hint: hint,
                        line: startLine
                    ) {
                        return resolved
                    }
                }
                for candidate in needles {
                    guard let lineRange = KoCallSiteReplacementApplier.findTextRangeOnLine(
                        needle: candidate,
                        in: source,
                        line: startLine
                    ) else { continue }
                    let utf8 = Array(source.utf8)
                    guard lineRange.upperBound <= utf8.count else { continue }
                    let slice = String(decoding: utf8[lineRange], as: UTF8.self)
                    if slice == candidate { return lineRange }
                }
                return nil
            }()
            guard let range else { return }
            let matched = String(decoding: Array(source.utf8)[range], as: UTF8.self)
            var replacementText = text
            if let methodName,
               matched.hasPrefix("\(methodName)("),
               let anchor = text.range(of: "\(methodName)("),
               anchor.lowerBound != text.startIndex
            {
                replacementText = String(text[anchor.lowerBound...])
            }
            replacements.append(
                Replacement(
                    offset: range.lowerBound,
                    length: range.count,
                    expectedNeedle: matched,
                    text: replacementText
                )
            )
        }
    }

    /// `KoKernel.ko_shared.ko_363_0.ko_get("k")` 在源文本定位失败时，回退为 `ko_get("k")` 等后缀。
    /// 拒绝把短调用替换成几乎全是空白的巨型文本（曾导致单文件数千空行）。
    private static func isReasonableReplacement(matched: String, text: String) -> Bool {
        let matchedNewlines = matched.filter(\.isNewline).count
        let textNewlines = text.filter(\.isNewline).count
        let labelDelta = text.filter { $0 == ":" }.count - matched.filter { $0 == ":" }.count
        if labelDelta >= 0, labelDelta <= 8,
           matched.contains("completion:") || matched.contains("{"),
           text.contains("completion:") || text.contains("{")
        {
            return true
        }
        if textNewlines > max(12, matchedNewlines + 8) { return false }
        if text.count > matched.count * 12, text.filter({ !$0.isWhitespace }).count < matched.count / 2 {
            return false
        }
        return true
    }

    private static func callNeedleCandidates(full: String, methodName: String?) -> [String] {
        var seen = Set<String>()
        var ordered: [String] = []
        func add(_ value: String) {
            let trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !trimmed.isEmpty, seen.insert(trimmed).inserted else { return }
            ordered.append(trimmed)
        }
        add(full)
        add(singleLineNeedle(full))
        if let methodName, let anchor = full.range(of: "\(methodName)(") {
            let suffix = String(full[anchor.lowerBound...])
            add(suffix)
            add(singleLineNeedle(suffix))
        }
        return ordered
    }

    private static func resolveTextRange(
        needle: String,
        in source: String,
        node: some SyntaxProtocol,
        converter: SourceLocationConverter,
        hint: Int,
        line: Int
    ) -> Range<Int>? {
        let lineNeedle = singleLineNeedle(needle)
        var candidates: [Range<Int>?] = [
            byteRange(of: node, converter: converter),
            findTextRange(needle: needle, in: source, near: hint),
        ]
        for delta in -2...2 {
            candidates.append(findTextRangeOnLine(needle: lineNeedle, in: source, line: line + delta))
            if lineNeedle != needle {
                candidates.append(findTextRangeOnLine(needle: needle, in: source, line: line + delta))
            }
        }
        for candidate in candidates {
            guard let range = candidate else { continue }
            let utf8 = Array(source.utf8)
            guard range.lowerBound >= 0, range.upperBound <= utf8.count else { continue }
            let slice = String(decoding: utf8[range], as: UTF8.self)
            if slice == needle || slice == lineNeedle { return range }
        }
        return nil
    }

    private static func byteRange(of node: some SyntaxProtocol, converter: SourceLocationConverter) -> Range<Int>? {
        let start = node.startLocation(converter: converter, afterLeadingTrivia: true)
        let end = node.endLocation(converter: converter, afterTrailingTrivia: true)
        guard end.offset > start.offset else { return nil }
        return start.offset..<end.offset
    }

    /// `SourceLocationConverter` 在闭包嵌套处偶发失效时，按 hint 偏移在源文本中定位节点。
    private static func findTextRange(needle: String, in source: String, near hint: Int) -> Range<Int>? {
        guard !needle.isEmpty else { return nil }
        let utf8 = Array(source.utf8)
        let clampedHint = max(0, min(hint, utf8.count))
        let windowStart = max(0, clampedHint - 96)
        let windowEnd = min(utf8.count, clampedHint + needle.utf8.count + 160)
        let window = String(decoding: utf8[windowStart..<windowEnd], as: UTF8.self)
        guard let local = window.range(of: needle) else { return nil }
        let lower = windowStart + window.distance(from: window.startIndex, to: local.lowerBound)
        return lower..<(lower + needle.utf8.count)
    }

    /// `SourceLocationConverter` 在 `guard let x = ko_*()` 等条件下失效时，按行号定位。
    private static func singleLineNeedle(_ needle: String) -> String {
        let parts = needle.split(whereSeparator: \.isNewline).map { String($0) }
        return parts.last ?? needle
    }

    private static func findTextRangeOnLine(needle: String, in source: String, line: Int) -> Range<Int>? {
        guard !needle.isEmpty, line >= 1 else { return nil }
        var offset = 0
        var lineIndex = 1
        for lineText in source.components(separatedBy: "\n") {
            if lineIndex == line {
                guard let local = lineText.range(of: needle) else { return nil }
                let lower = offset + lineText.distance(from: lineText.startIndex, to: local.lowerBound)
                return lower..<(lower + needle.utf8.count)
            }
            offset += lineText.utf8.count + 1
            lineIndex += 1
        }
        return nil
    }
}
