import Foundation

/// return-wrap 生成的 `KoRRet_*` carrier 与引用它的方法放在同一 Swift 文件（顶层，不插入 type body）。
enum KoRegroupReturnWrapCarrierSync {
    private static let carrierHeaderPattern = #"(?:struct|class) (KoRRet_[A-F0-9]{4})\s*\{"#

    static func buildCarrierIndex(directory: URL) throws -> [String: String] {
        var index: [String: String] = [:]
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter { $0.pathExtension == "swift" }

        for url in urls {
            let source = try String(contentsOf: url, encoding: .utf8)
            for (name, block) in extractCarrierTypes(from: source) {
                index[name] = block
            }
        }
        return index
    }

    static func carrierNames(in classPlan: KoRegroupClassPlan) -> Set<String> {
        Set(classPlan.methods.compactMap { plan -> String? in
            guard let type = plan.method.returnTypeText?.trimmingCharacters(in: .whitespacesAndNewlines),
                  type.hasPrefix("KoRRet_")
            else { return nil }
            return type
        })
    }

    static func carrierNames(in classPlans: [KoRegroupClassPlan]) -> Set<String> {
        classPlans.reduce(into: Set<String>()) { result, plan in
            result.formUnion(carrierNames(in: plan))
        }
    }

    /// 把 `names` 对应的 carrier 追加到文件末尾（顶层），已存在的类型名会跳过。
    /// `alreadyPlacedGlobally` 为其它文件已落地的 carrier，避免模块级重复定义。
    static func appendCarriers(
        to source: String,
        names: Set<String>,
        index: [String: String],
        alreadyPlacedGlobally: Set<String> = []
    ) -> String {
        let missing = names
            .subtracting(existingCarrierNames(in: source))
            .subtracting(alreadyPlacedGlobally)
            .sorted()
        let blocks = missing.compactMap { index[$0] }
        guard !blocks.isEmpty else { return source }

        var text = source.trimmingCharacters(in: .whitespacesAndNewlines)
        text += "\n\n" + blocks.joined(separator: "\n\n") + "\n"
        return text
    }

    static func newlyAppendedCarrierNames(
        before: String,
        after: String
    ) -> Set<String> {
        existingCarrierNames(in: after).subtracting(existingCarrierNames(in: before))
    }

    static func appendCarriers(
        to source: String,
        carriers: [KoReturnWrapCarrierPlan]
    ) -> String {
        var index: [String: String] = [:]
        for carrier in carriers {
            index[carrier.structName] = KoReturnWrapCarrierCodegen.render(carrier)
        }
        return appendCarriers(to: source, names: Set(index.keys), index: index)
    }

    /// 删除在多个 Swift 文件中重复定义的 carrier，仅保留首个引用该类型的文件中的定义。
    static func pruneDuplicateCrossFileCarriers(in directory: URL) throws {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter { $0.pathExtension == "swift" }

        var definitionsByName: [String: [URL]] = [:]
        for url in urls {
            let source = try String(contentsOf: url, encoding: .utf8)
            for (name, _) in extractCarrierTypes(from: source) {
                definitionsByName[name, default: []].append(url)
            }
        }

        for (name, files) in definitionsByName where files.count > 1 {
            let keeper = files.sorted { $0.lastPathComponent < $1.lastPathComponent }.first!
            let removeFrom = files.filter { $0 != keeper }
            for url in removeFrom {
                let source = try String(contentsOf: url, encoding: .utf8)
                let pruned = removeCarriers(from: source, names: [name])
                guard pruned != source else { continue }
                try pruned.write(to: url, atomically: true, encoding: .utf8)
            }
        }
    }

    /// 删除文件中已无 `ko_*` 方法引用的 carrier 定义（方法迁走后避免与 KoR 文件重复）。
    static func pruneOrphanCarriers(in directory: URL) throws {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter { $0.pathExtension == "swift" }

        for url in urls {
            let source = try String(contentsOf: url, encoding: .utf8)
            let file = KoSourceFile(url: url, relativePath: url.lastPathComponent, text: source)
            let tree = KoSyntaxParser.parse(file: file)
            let methods = KoReturnWrapMethodCollector(file: file.relativePath).collect(tree: tree)
            let referenced = Set(methods.compactMap { method -> String? in
                guard let type = method.returnTypeText?.trimmingCharacters(in: .whitespacesAndNewlines),
                      type.hasPrefix("KoRRet_")
                else { return nil }
                return type
            })
            let orphans = existingCarrierNames(in: source).subtracting(referenced)
            guard !orphans.isEmpty else { continue }
            let pruned = removeCarriers(from: source, names: orphans)
            guard pruned != source else { continue }
            try pruned.write(to: url, atomically: true, encoding: .utf8)
        }
    }

    static func removeCarriers(from source: String, names: Set<String>) -> String {
        let blocks = extractCarrierTypes(from: source).filter { names.contains($0.name) }
        guard !blocks.isEmpty else { return source }

        var result = source
        for (_, block) in blocks.reversed() {
            guard let range = result.range(of: block, options: .backwards) else { continue }
            var removeStart = range.lowerBound
            var removeEnd = range.upperBound
            if removeStart > result.startIndex, result[result.index(before: removeStart)] == "\n" {
                removeStart = result.index(before: removeStart)
            }
            if removeEnd < result.endIndex, result[removeEnd] == "\n" {
                removeEnd = result.index(after: removeEnd)
            }
            result.removeSubrange(removeStart..<removeEnd)
        }
        return result
    }

    static func existingCarrierNames(in source: String) -> Set<String> {
        guard let regex = try? NSRegularExpression(pattern: carrierHeaderPattern) else { return [] }
        let ns = source as NSString
        let matches = regex.matches(in: source, range: NSRange(location: 0, length: ns.length))
        return Set(matches.compactMap { match -> String? in
            guard match.numberOfRanges >= 2 else { return nil }
            return ns.substring(with: match.range(at: 1))
        })
    }

    static func extractCarrierTypes(from source: String) -> [(name: String, block: String)] {
        guard let regex = try? NSRegularExpression(pattern: carrierHeaderPattern) else { return [] }
        let ns = source as NSString
        let fullRange = NSRange(location: 0, length: ns.length)
        var results: [(String, String)] = []
        var seen = Set<String>()

        regex.enumerateMatches(in: source, range: fullRange) { match, _, _ in
            guard
                let match,
                match.numberOfRanges >= 2,
                let nameRange = Range(match.range(at: 1), in: source)
            else { return }

            let name = String(source[nameRange])
            guard seen.insert(name).inserted else { return }
            guard
                let matchRange = Range(match.range, in: source),
                let braceIndex = source[matchRange].lastIndex(of: "{"),
                let blockRange = balancedBlockRange(in: source, openingBraceAt: braceIndex)
            else {
                return
            }
            let block = String(source[matchRange.lowerBound...blockRange.upperBound])
            results.append((name, block))
        }
        return results
    }

    private static func balancedBlockRange(in source: String, openingBraceAt index: String.Index) -> ClosedRange<String.Index>? {
        guard index < source.endIndex, source[index] == "{" else { return nil }
        var depth = 0
        var i = index
        while i < source.endIndex {
            let ch = source[i]
            if ch == "{" {
                depth += 1
            } else if ch == "}" {
                depth -= 1
                if depth == 0 {
                    return index...i
                }
            }
            i = source.index(after: i)
        }
        return nil
    }
}
