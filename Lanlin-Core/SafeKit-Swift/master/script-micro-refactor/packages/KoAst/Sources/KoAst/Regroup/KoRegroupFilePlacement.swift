import Foundation

enum KoRegroupFilePlacementError: Error, CustomStringConvertible {
    case noHostFiles

    var description: String {
        switch self {
        case .noHostFiles:
            return "no eligible KoR*.swift host files for code placement"
        }
    }
}

/// Shared helpers for placing generated code into existing Core files.
enum KoRegroupFilePlacement {
    static func eligibleHostFiles(in directory: URL, excluding: Set<String> = []) -> [String] {
        guard let urls = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ) else { return [] }
        return urls
            .filter { $0.pathExtension == "swift" }
            .map(\.lastPathComponent)
            .filter { name in
                name.hasPrefix("KoR") && name.hasSuffix(".swift")
                    && !excluding.contains(name)
                    && name.range(of: #"_d\d+\.swift$"#, options: .regularExpression) == nil
                    && name.range(of: #"_e\d+\.swift$"#, options: .regularExpression) == nil
            }
            .sorted()
    }

    static func pickHost(from hosts: [String], rng: inout KoSeededRNG) -> String? {
        guard !hosts.isEmpty else { return nil }
        return hosts[rng.nextInt(upperBound: hosts.count)]
    }

    /// Append `body` at file end (safe for post-patch scatter; avoids splitting protocol/class blocks).
    static func appendToFile(
        at url: URL,
        imports: Set<String>,
        body: String
    ) throws {
        var text = try String(contentsOf: url, encoding: .utf8)
        if !imports.isEmpty {
            text = KoRegroupFileMerger.mergeImports(into: text, imports: Array(imports))
        }
        let block = "\n\n" + body.trimmingCharacters(in: .whitespacesAndNewlines) + "\n"
        if !text.hasSuffix("\n") {
            text += "\n"
        }
        text += block
        try text.write(to: url, atomically: true, encoding: .utf8)
    }

    /// Top-level type names declared anywhere under `directory` (class/struct/enum).
    static func declaredTypeNames(in directory: URL, excluding: Set<String> = []) -> Set<String> {
        guard let urls = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ) else { return [] }
        guard let regex = try? NSRegularExpression(
            pattern: #"(?:final\s+class|class|struct|enum)\s+([A-Za-z_][A-Za-z0-9_]*)"#
        ) else { return [] }
        var names = Set<String>()
        for url in urls where url.pathExtension == "swift" {
            if excluding.contains(url.lastPathComponent) { continue }
            guard let source = try? String(contentsOf: url, encoding: .utf8) else { continue }
            let range = NSRange(source.startIndex..., in: source)
            for match in regex.matches(in: source, options: [], range: range) where match.numberOfRanges > 1 {
                guard let swiftRange = Range(match.range(at: 1), in: source) else { continue }
                names.insert(String(source[swiftRange]))
            }
        }
        return names
    }

    /// Insert `body` at a random position: after imports, between top-level types, or at file end.
    static func insertIntoFile(
        at url: URL,
        imports: Set<String>,
        body: String,
        rng: inout KoSeededRNG
    ) throws {
        var text = try String(contentsOf: url, encoding: .utf8)
        if !imports.isEmpty {
            text = KoRegroupFileMerger.mergeImports(into: text, imports: Array(imports))
        }
        let block = "\n\n" + body.trimmingCharacters(in: .whitespacesAndNewlines) + "\n\n"
        let insertAt = randomInsertIndex(in: text, rng: &rng)
        text.insert(contentsOf: block, at: insertAt)
        try text.write(to: url, atomically: true, encoding: .utf8)
    }

    static func randomInsertIndex(in source: String, rng: inout KoSeededRNG) -> String.Index {
        var candidates: [String.Index] = []
        if let head = indexAfterImports(in: source) {
            candidates.append(head)
        }
        candidates.append(contentsOf: topLevelDeclarationEndIndices(in: source))
        if candidates.isEmpty {
            return source.endIndex
        }
        return candidates[rng.nextInt(upperBound: candidates.count)]
    }

    private static func indexAfterImports(in source: String) -> String.Index? {
        var lastImportEnd: String.Index?
        var lineStart = source.startIndex
        var seenImport = false
        while lineStart < source.endIndex {
            let lineEnd = source[lineStart...].firstIndex(of: "\n") ?? source.endIndex
            let trimmed = source[lineStart..<lineEnd].trimmingCharacters(in: .whitespaces)
            if trimmed.hasPrefix("import ") || trimmed.hasPrefix("@preconcurrency import ") {
                lastImportEnd = lineEnd < source.endIndex ? source.index(after: lineEnd) : source.endIndex
                seenImport = true
            } else if seenImport, !trimmed.isEmpty {
                return lastImportEnd ?? lineStart
            } else if !seenImport, !trimmed.isEmpty {
                return source.startIndex
            }
            lineStart = lineEnd < source.endIndex ? source.index(after: lineEnd) : source.endIndex
        }
        return lastImportEnd ?? source.startIndex
    }

    private static func topLevelDeclarationEndIndices(in source: String) -> [String.Index] {
        var ends: [String.Index] = []
        var lineStart = source.startIndex
        while lineStart < source.endIndex {
            let lineEnd = source[lineStart...].firstIndex(of: "\n") ?? source.endIndex
            let trimmed = source[lineStart..<lineEnd].trimmingCharacters(in: .whitespaces)
            if isTopLevelDeclaration(trimmed),
               let closeEnd = endOfBalancedBraceBlock(in: source, startingAt: lineStart) {
                ends.append(closeEnd)
            }
            lineStart = lineEnd < source.endIndex ? source.index(after: lineEnd) : source.endIndex
        }
        return ends
    }

    private static func isTopLevelDeclaration(_ line: String) -> Bool {
        line.hasPrefix("final class ")
            || line.hasPrefix("class ")
            || line.hasPrefix("struct ")
            || line.hasPrefix("enum ")
            || line.hasPrefix("extension ")
            || line.hasPrefix("@objcMembers class ")
            || line.hasPrefix("@objc class ")
    }

    /// Layer-2 nested types belong after the host type's closing brace, not inside it.
    static func appendLayer2Blocks(to source: String, hostTypeName: String, blocks: [String]) -> String {
        let trimmedBlocks = filterNewLayer2Blocks(blocks, existingSource: source)
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
        guard !trimmedBlocks.isEmpty else { return source }
        let payload = "\n\n" + trimmedBlocks.joined(separator: "\n\n") + "\n"
        if let range = KoRegroupTypeBlockExtractor.blockRange(source: source, typeName: hostTypeName) {
            var result = source
            result.insert(contentsOf: payload, at: range.upperBound)
            return result
        }
        return source + payload
    }

    /// Skip layer-2 blocks whose type name is already declared in the host file (idempotent append).
    static func filterNewLayer2Blocks(_ blocks: [String], existingSource: String) -> [String] {
        let existing = KoRegroupClassNameExtractor.extract(from: existingSource)
        guard !existing.isEmpty else { return blocks }
        return blocks.filter { block in
            guard let name = KoRegroupClassNameExtractor.firstTypeName(in: block) else { return true }
            return !existing.contains(name)
        }
    }

    private static func endOfBalancedBraceBlock(in source: String, startingAt: String.Index) -> String.Index? {
        guard let openBrace = source[startingAt...].firstIndex(of: "{") else { return nil }
        guard let close = KoRegroupTypeBlockExtractor.findMatchingCloseBrace(in: source, open: openBrace) else {
            return nil
        }
        let afterClose = source.index(after: close)
        if afterClose < source.endIndex, source[afterClose] == "\n" {
            return source.index(after: afterClose)
        }
        return afterClose
    }
}
