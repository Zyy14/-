import Foundation

/// Text-level call-site rewriter for qualified member calls that SwiftSyntax may miss
/// after layer-2 method moves (e.g. `KoR72D_2.ko_current.ko_orderRemove` → holder path).
enum KoRegroupCallSiteRewriter {
    static func rewrite(_ source: String, routing: [String: KoRegroupMethodRoute]) -> String {
        var result = source
        for method in routing.keys.sorted(by: { $0.count > $1.count }) {
            guard !method.hasSuffix("Impl") else { continue }
            guard let route = routing[method] else { continue }
            result = replaceQualifiedCalls(
                method: method,
                accessPath: route.accessPath,
                in: result
            )
        }
        return result
    }

    private static func replaceQualifiedCalls(method: String, accessPath: String, in text: String) -> String {
        var result = text
        for suffix in ["(", " (", " {", " {"] {
            let token = ".\(method)\(suffix)"
            let target = "\(accessPath).\(method)\(suffix)"
            var searchStart = result.startIndex
            while let range = result.range(of: token, range: searchStart..<result.endIndex) {
                guard var prefixStart = findQualifiedPrefixStart(in: result, endingBefore: range.lowerBound) else {
                    searchStart = range.upperBound
                    continue
                }
                prefixStart = extendToKoRTypeStart(in: result, prefixStart: prefixStart, endingBefore: range.lowerBound)
                let prefix = String(result[prefixStart..<range.lowerBound])
                    .trimmingCharacters(in: .whitespaces)
                let existingCall = String(result[prefixStart..<range.upperBound])
                if existingCall == target {
                    searchStart = range.upperBound
                    continue
                }
                if prefix == "KoR", accessPath.hasPrefix("KoR") {
                    searchStart = range.upperBound
                    continue
                }
                if prefix == accessPath {
                    searchStart = range.upperBound
                    continue
                }
                // Collapse layer-2 holder indirection: Host.ko_holder.method → Host.method
                if prefix.hasPrefix(accessPath + ".") {
                    result.replaceSubrange(prefixStart..<range.upperBound, with: target)
                    searchStart = result.index(prefixStart, offsetBy: target.count, limitedBy: result.endIndex) ?? result.endIndex
                    continue
                }
                // Upgrade stale parent holder: `KoR948_0.ko_default.ko_get` → `…ko_2cd_0.ko_get`
                if accessPath.hasPrefix(prefix + ".") {
                    result.replaceSubrange(prefixStart..<range.upperBound, with: target)
                    searchStart = result.index(prefixStart, offsetBy: target.count, limitedBy: result.endIndex) ?? result.endIndex
                    continue
                }
                if (prefix.hasPrefix(accessPath + ".") && prefix.hasPrefix("KoR"))
                    || prefix.contains("let ")
                    || prefix.contains("=")
                    || prefix.contains("??")
                    || prefix.contains(".delegate =")
                    || isAssignmentLinePrefix(prefix, in: result, prefixStart: prefixStart)
                    || (!isRewritableReceiverPrefix(prefix) && !isShortKernelAlias(prefix))
                    || (hasNullCoalescenceBefore(in: result, prefixStart: prefixStart) && !prefix.contains(".")) {
                    searchStart = range.upperBound
                    continue
                }
                result.replaceSubrange(prefixStart..<range.upperBound, with: target)
                searchStart = result.index(prefixStart, offsetBy: target.count, limitedBy: result.endIndex) ?? result.endIndex
            }
        }
        return result
    }

    private static func findQualifiedPrefixStart(in text: String, endingBefore dotIndex: String.Index) -> String.Index? {
        guard dotIndex > text.startIndex else { return nil }
        var start = text.index(before: dotIndex)
        while start > text.startIndex {
            let prev = text.index(before: start)
            let ch = text[prev]
            if ch == " " || ch == "\n" || ch == "\t" || ch == ";" || ch == ")" || ch == "(" || ch == "?" || ch == "}" {
                break
            }
            if ch == "." || ch.isLetter || ch.isNumber || ch == "_" {
                if ch.isUppercase, prev > text.startIndex {
                    let beforePrev = text[text.index(before: prev)]
                    if beforePrev.isLowercase {
                        // Do not split inside KoR* type names like KoRFC8_0 (Ko + R + …).
                        if beforePrev == "o" {
                            let koIndex = text.index(before: prev)
                            if koIndex > text.startIndex, text[text.index(before: koIndex)] == "K" {
                                start = prev
                                continue
                            }
                        }
                        let aheadEnd = text.index(prev, offsetBy: 3, limitedBy: dotIndex)
                            ?? dotIndex
                        if text[prev..<aheadEnd] == "KoR" {
                            break
                        }
                    }
                }
                start = prev
            } else {
                break
            }
        }
        let prefixStart = start
        guard prefixStart < dotIndex else { return nil }
        let ch = text[prefixStart]
        guard ch == "." || ch.isLetter || ch.isNumber || ch == "_" else { return nil }
        return prefixStart
    }

    /// Walk back to the leading `K` when the receiver is a `KoR…` type name split mid-identifier.
    private static func extendToKoRTypeStart(
        in text: String,
        prefixStart: String.Index,
        endingBefore dotIndex: String.Index
    ) -> String.Index {
        guard prefixStart < dotIndex else { return prefixStart }
        let receiver = text[prefixStart..<dotIndex]
        guard receiver.first?.isLetter == true, !receiver.hasPrefix("KoR") else { return prefixStart }
        var idx = prefixStart
        while idx > text.startIndex {
            let prev = text.index(before: idx)
            if prev > text.startIndex,
               text[prev] == "K",
               text[text.index(after: prev)] == "o",
               text[text.index(prev, offsetBy: 2, limitedBy: dotIndex) ?? dotIndex] == "R"
            {
                return prev
            }
            if text[prev].isWhitespace || text[prev] == ";" || text[prev] == ")" || text[prev] == "(" {
                break
            }
            idx = prev
        }
        return prefixStart
    }

    /// Only rewrite calls on explicit receivers (`self`, KoR*, KoKernel*, or dotted paths).
    /// Bare locals like `uuid` must not be treated as receivers after glued lines.
    private static func isRewritableReceiverPrefix(_ prefix: String) -> Bool {
        if prefix == "self" || prefix.hasPrefix("KoR") || prefix.hasPrefix("KoKernel") {
            return true
        }
        return prefix.contains(".")
    }

    /// SwiftSyntax `description` may introduce `let k = KoKernel.ko_shared` aliases.
    private static func isShortKernelAlias(_ prefix: String) -> Bool {
        guard prefix.count <= 3 else { return false }
        return prefix.allSatisfy { $0.isLetter || $0 == "_" }
    }

    private static func hasNullCoalescenceBefore(in text: String, prefixStart: String.Index) -> Bool {
        var idx = prefixStart
        while idx > text.startIndex, text[text.index(before: idx)].isWhitespace {
            idx = text.index(before: idx)
        }
        guard idx > text.startIndex else { return false }
        let end = idx
        let start = text.index(end, offsetBy: -2, limitedBy: text.startIndex) ?? text.startIndex
        return text[start..<end] == "??"
    }

    /// Skip rewrites when the receiver sits on the same source line as `.delegate =`.
    private static func isAssignmentLinePrefix(
        _ prefix: String,
        in text: String,
        prefixStart: String.Index
    ) -> Bool {
        var lineStart = prefixStart
        while lineStart > text.startIndex {
            let prev = text.index(before: lineStart)
            if text[prev] == "\n" { break }
            lineStart = prev
        }
        let linePrefix = String(text[lineStart..<prefixStart])
        return linePrefix.contains(".delegate =")
            || linePrefix.contains("?.delegate =")
    }
}
