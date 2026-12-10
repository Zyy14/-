import Foundation

enum KoRegroupTypeBlockExtractor {
    static func blockRange(source: String, typeName: String) -> Range<String.Index>? {
        guard let start = declarationStart(source: source, typeName: typeName) else { return nil }
        guard let open = source[start...].firstIndex(of: "{") else { return nil }
        guard let close = findMatchingCloseBrace(in: source, open: open) else { return nil }
        return start..<source.index(after: close)
    }

    static func block(source: String, typeName: String) -> String? {
        guard let range = blockRange(source: source, typeName: typeName) else { return nil }
        return String(source[range])
    }

    static func orderedTypeNames(in source: String) -> [String] {
        guard let regex = try? NSRegularExpression(
            pattern: #"(?:final\s+class|class|struct|enum)\s+(KoR[A-F0-9]+(?:_[0-9]+)+)"#
        ) else { return [] }
        let range = NSRange(source.startIndex..., in: source)
        var names: [String] = []
        for match in regex.matches(in: source, options: [], range: range) where match.numberOfRanges > 1 {
            guard let swiftRange = Range(match.range(at: 1), in: source) else { continue }
            names.append(String(source[swiftRange]))
        }
        return names
    }

    static func methodSectionStart(in block: String) -> String.Index? {
        guard let regex = try? NSRegularExpression(
            pattern: #"(?m)^\s*(?:@\w+\s+)*@objc\s+(?:static\s+)?func\s+ko_"#
        ) else { return nil }
        let ns = block as NSString
        if let match = regex.firstMatch(in: block, range: NSRange(location: 0, length: ns.length)),
           let range = Range(match.range, in: block)
        {
            return range.lowerBound
        }
        guard let regex2 = try? NSRegularExpression(
            pattern: #"(?m)^\s*(?:@\w+\s+)*(?:static\s+)?func\s+ko_"#
        ) else { return nil }
        if let match = regex2.firstMatch(in: block, range: NSRange(location: 0, length: ns.length)),
           let range = Range(match.range, in: block)
        {
            return range.lowerBound
        }
        return nil
    }

    static func declarationStart(source: String, typeName: String) -> String.Index? {
        for marker in ["final class \(typeName)", "struct \(typeName)", "enum \(typeName)"] {
            if let range = source.range(of: marker) {
                return range.lowerBound
            }
        }
        return nil
    }

    static func findMatchingCloseBrace(in source: String, open: String.Index) -> String.Index? {
        var depth = 0
        var index = open
        var inLineComment = false
        var inBlockComment = false
        var inString = false
        while index < source.endIndex {
            let ch = source[index]
            if inLineComment {
                if ch == "\n" { inLineComment = false }
                index = source.index(after: index)
                continue
            }
            if inBlockComment {
                if ch == "*", source.index(after: index) < source.endIndex, source[source.index(after: index)] == "/" {
                    inBlockComment = false
                    index = source.index(after: source.index(after: index))
                    continue
                }
                index = source.index(after: index)
                continue
            }
            if inString {
                if ch == "\\", source.index(after: index) < source.endIndex {
                    index = source.index(after: source.index(after: index))
                    continue
                }
                if ch == "\"" { inString = false }
                index = source.index(after: index)
                continue
            }
            if ch == "/" {
                let next = source.index(after: index)
                if next < source.endIndex {
                    let nextCh = source[next]
                    if nextCh == "/" {
                        inLineComment = true
                        index = source.index(after: next)
                        continue
                    }
                    if nextCh == "*" {
                        inBlockComment = true
                        index = source.index(after: next)
                        continue
                    }
                }
            }
            if ch == "\"" {
                inString = true
                index = source.index(after: index)
                continue
            }
            if ch == "{" { depth += 1 }
            if ch == "}" {
                depth -= 1
                if depth == 0 { return index }
            }
            index = source.index(after: index)
        }
        return nil
    }

    static func capture(_ pattern: String, in source: String) -> String? {
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return nil }
        let range = NSRange(source.startIndex..., in: source)
        guard let match = regex.firstMatch(in: source, options: [], range: range),
              match.numberOfRanges > 1,
              let swiftRange = Range(match.range(at: 1), in: source)
        else { return nil }
        return String(source[swiftRange])
    }
}
