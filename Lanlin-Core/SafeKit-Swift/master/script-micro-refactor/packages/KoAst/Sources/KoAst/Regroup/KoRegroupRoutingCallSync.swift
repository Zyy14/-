import Foundation
import SwiftSyntax

/// 基于「ko_* 方法名全局唯一」+ definitive routing catalog 的调用同步（AST，非 regex）。
enum KoRegroupRoutingCallSync {
    /// 文件级：裸调用 qualify；qualified 调用仅在前缀 ≠ routing[method].accessPath 时替换。
    static func sync(
        source: String,
        fileName: String,
        routing: [String: KoRegroupMethodRoute]
    ) -> String {
        let trimmed = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return source }
        let file = KoSourceFile(
            url: URL(fileURLWithPath: fileName),
            relativePath: fileName,
            text: source
        )
        var tree = KoSyntaxParser.parse(file: file)
        tree = KoRegroupCallRewriter(sourceFile: file, routing: routing).visit(tree)
        return KoRegroupSyntaxEmitter.emitSourceFile(tree)
    }

    /// 用最新 routing 重生成 delegate 类块（避免 L1 写入的 stale accessPath）。
    static func resyncDelegateClasses(
        in directory: URL,
        delegateClasses: [KoRegroupDelegateClassPlan],
        regroupPlan: KoRegroupPlan
    ) throws -> Int {
        guard !delegateClasses.isEmpty else { return 0 }
        let catalog = KoCallSitePlanCatalog.build(fromDirectory: directory, seed: regroupPlan.seedValue)
        let returnIndex = KoRegroupDelegateReturnForward.buildIndex(fromDirectory: directory)
        var changed = 0
        for delegate in delegateClasses {
            guard let url = findFile(containing: delegate.className, in: directory) else { continue }
            let source = try String(contentsOf: url, encoding: .utf8)
            let block = KoRegroupGenerator.generateDelegateClassBlock(
                plan: delegate,
                regroupPlan: regroupPlan,
                callSiteCatalog: catalog,
                returnIndex: returnIndex
            )
            guard let updated = replaceTypeBlock(named: delegate.className, in: source, with: block) else { continue }
            guard updated != source else { continue }
            try updated.write(to: url, atomically: true, encoding: .utf8)
            changed += 1
        }
        return changed
    }

    private static func findFile(containing className: String, in directory: URL) -> URL? {
        guard let urls = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ) else { return nil }
        for url in urls where url.pathExtension == "swift" {
            guard let text = try? String(contentsOf: url, encoding: .utf8),
                  text.contains("class \(className)") || text.contains("final class \(className)")
            else { continue }
            return url
        }
        return nil
    }

    private static func replaceTypeBlock(named typeName: String, in source: String, with block: String) -> String? {
        for marker in ["final class \(typeName)", "class \(typeName)"] {
            guard let start = source.range(of: marker) else { continue }
            guard let open = source[start.lowerBound...].firstIndex(of: "{"),
                  let close = findMatchingCloseBrace(in: source, open: open)
            else { continue }
            let end = source.index(after: close)
            var result = source
            result.replaceSubrange(start.lowerBound..<end, with: block.trimmingCharacters(in: .whitespacesAndNewlines) + "\n")
            return result
        }
        return nil
    }

    private static func findMatchingCloseBrace(in source: String, open: String.Index) -> String.Index? {
        var depth = 0
        var index = open
        while index < source.endIndex {
            let ch = source[index]
            if ch == "{" { depth += 1 }
            if ch == "}" {
                depth -= 1
                if depth == 0 { return index }
            }
            index = source.index(after: index)
        }
        return nil
    }
}
