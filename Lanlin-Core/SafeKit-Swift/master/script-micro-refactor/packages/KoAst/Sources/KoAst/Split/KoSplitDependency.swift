import Foundation

enum KoSplitDependency {
    /// 块内 `guard let` 引入的名字若在同函数后续仍使用，不可拆成无参闭包/无参 helper（会丢作用域）。
    static func downstreamUsesLocalBindings(block: KoSplitBlock, downstream: String) -> Bool {
        let locals = localBindings(in: block.bodyText)
        guard !locals.isEmpty else { return false }
        if exportsBindingsViaOptionalTuple(block: block, locals: locals) {
            return false
        }
        return locals.contains { downstreamReferences($0, in: downstream) }
    }

    /// `out:(vc:…)? bind:(vc, web, launch)` 已通过元组导出，允许拆分
    private static func exportsBindingsViaOptionalTuple(block: KoSplitBlock, locals: Set<String>) -> Bool {
        let out = block.outSignature.trimmingCharacters(in: .whitespaces)
        guard out.hasSuffix("?"), out.hasPrefix("(") else { return false }
        guard let bind = block.resultBind?.trimmingCharacters(in: .whitespaces),
              bind.hasPrefix("("), bind.contains(",") else {
            return false
        }
        let names = Set(tupleNames(fromBind: bind))
        return !names.isEmpty && locals.isSubset(of: names)
    }

    private static func tupleNames(fromBind bind: String) -> [String] {
        let inner = String(bind.dropFirst().dropLast())
        return inner.split(separator: ",").map {
            $0.trimmingCharacters(in: .whitespaces)
        }.filter { !$0.isEmpty }
    }

    static func localBindings(in body: String) -> Set<String> {
        var names = Set<String>()
        for line in body.components(separatedBy: "\n") {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            guard trimmed.contains("guard ") else { continue }
            for segment in trimmed.components(separatedBy: "let ") {
                let piece = segment.trimmingCharacters(in: .whitespaces)
                guard let name = firstIdentifier(in: piece) else { continue }
                guard !reserved.contains(name) else { continue }
                if piece.contains("=") || piece.contains(",") || piece.hasPrefix(name) {
                    names.insert(name)
                }
            }
        }
        return names
    }

    private static let reserved: Set<String> = ["self", "nil", "true", "false"]

    private static func firstIdentifier(in text: String) -> String? {
        var name = ""
        for ch in text {
            if ch.isLetter || ch == "_" {
                name.append(ch)
            } else if !name.isEmpty {
                break
            }
        }
        return name.isEmpty ? nil : name
    }

    private static func downstreamReferences(_ name: String, in downstream: String) -> Bool {
        let pattern = #"\b\#(NSRegularExpression.escapedPattern(for: name))\b"#
        return downstream.range(of: pattern, options: .regularExpression) != nil
    }
}
