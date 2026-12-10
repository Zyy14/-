import Foundation
import SwiftParser
import SwiftSyntax

/// `extension KoKernel { typealias … }` 在 regroup 搬迁后：保留声明于 KoKernel，并在 KoR* 中限定为 `KoKernel.TypeName`。
enum KoRegroupKernelTypeAliasSupport {
    struct Entry: Equatable {
        let name: String
        let typeText: String
    }

    static func collect(from files: [KoSourceFile]) -> [Entry] {
        var seen = Set<String>()
        var result: [Entry] = []
        for file in files {
            guard let tree = try? Parser.parse(source: file.text) else { continue }
            result.append(contentsOf: KernelTypeAliasCollector.collect(from: tree, seen: &seen))
        }
        return result
    }

    static func apply(directory: URL, entries: [Entry]) throws {
        guard !entries.isEmpty else { return }
        let names = Set(entries.map(\.name))
        try ensurePreserved(in: directory, entries: entries)
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter { $0.pathExtension == "swift" }
        for url in urls {
            var source = try String(contentsOf: url, encoding: .utf8)
            let original = source
            if url.lastPathComponent == "KoKernel.swift" { continue }
            source = qualifyReferences(in: source, aliasNames: names)
            guard source != original else { continue }
            try source.write(to: url, atomically: true, encoding: .utf8)
        }
    }

    static func ensurePreserved(in directory: URL, entries: [Entry]) throws {
        let kernelURL = directory.appendingPathComponent("KoKernel.swift")
        guard FileManager.default.fileExists(atPath: kernelURL.path) else { return }
        var source = try String(contentsOf: kernelURL, encoding: .utf8)
        let missing = entries.filter { !source.contains("typealias \($0.name)") }
        guard !missing.isEmpty else { return }
        let block = missing.map { "    typealias \($0.name) = \($0.typeText)" }.joined(separator: "\n")
        if let range = source.range(of: "extension KoKernel {") {
            source.insert(contentsOf: "\n\(block)", at: range.upperBound)
        } else if let range = source.range(of: "extension KoKernel\n{") {
            source.insert(contentsOf: "\n\(block)", at: range.upperBound)
        } else {
            source += "\n\nextension KoKernel {\n\(block)\n}\n"
        }
        try source.write(to: kernelURL, atomically: true, encoding: .utf8)
    }

    static func qualifyReferences(in source: String, aliasNames: Set<String>) -> String {
        guard !aliasNames.isEmpty else { return source }
        let ordered = aliasNames.sorted { $0.count > $1.count }
        return source
            .split(separator: "\n", omittingEmptySubsequences: false)
            .map { line -> String in
                var s = String(line)
                if s.contains("typealias ") { return s }
                for name in ordered {
                    s = replaceUnqualifiedType(name, in: s, qualified: "KoKernel.\(name)")
                }
                return s
            }
            .joined(separator: "\n")
    }

    private static func replaceUnqualifiedType(_ name: String, in line: String, qualified: String) -> String {
        guard line.contains(name) else { return line }
        guard let regex = try? NSRegularExpression(
            pattern: "(?<![A-Za-z0-9_\\.])\(NSRegularExpression.escapedPattern(for: name))(?![A-Za-z0-9_])"
        ) else { return line }
        let ns = line as NSString
        var result = ""
        var last = 0
        let fullRange = NSRange(location: 0, length: ns.length)
        regex.enumerateMatches(in: line, range: fullRange) { match, _, _ in
            guard let match else { return }
            let loc = match.range.location
            if loc > 0, ns.character(at: loc - 1) == 46 { return }
            result += ns.substring(with: NSRange(location: last, length: loc - last))
            result += qualified
            last = loc + match.range.length
        }
        if last == 0 { return line }
        result += ns.substring(from: last)
        return result
    }
}

private enum KernelTypeAliasCollector {
    static func collect(from tree: SourceFileSyntax, seen: inout Set<String>) -> [KoRegroupKernelTypeAliasSupport.Entry] {
        let visitor = KernelTypeAliasVisitor(existing: seen)
        visitor.walk(tree)
        seen.formUnion(visitor.seen)
        return visitor.entries
    }
}

private final class KernelTypeAliasVisitor: SyntaxVisitor {
    private var extensionStack: [String] = []
    private(set) var entries: [KoRegroupKernelTypeAliasSupport.Entry] = []
    private(set) var seen: Set<String>

    init(existing: Set<String>) {
        self.seen = existing
        super.init(viewMode: .sourceAccurate)
    }

    override func visit(_ node: ExtensionDeclSyntax) -> SyntaxVisitorContinueKind {
        extensionStack.append(node.extendedType.trimmedDescription)
        return .visitChildren
    }

    override func visitPost(_ node: ExtensionDeclSyntax) {
        _ = extensionStack.popLast()
    }

    override func visit(_ node: TypeAliasDeclSyntax) -> SyntaxVisitorContinueKind {
        guard extensionStack.last == "KoKernel" else { return .skipChildren }
        let name = node.name.text
        guard !seen.contains(name) else { return .skipChildren }
        let typeText = node.initializer.value.trimmedDescription
        guard !typeText.isEmpty else { return .skipChildren }
        seen.insert(name)
        entries.append(.init(name: name, typeText: typeText))
        return .skipChildren
    }
}
