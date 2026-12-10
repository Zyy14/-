import Foundation

enum KoRegroupInstanceStaticCallSync {
    static func sync(
        source: String,
        fileName: String,
        plan: KoRegroupInstanceStaticPlan,
        holderPropertyTypes: [String: String],
        kernelHostProperties: [String: String] = [:],
        nestedHolderLinks: [KoRegroupInstanceStaticAnalyzer.NestedHolderLink] = []
    ) -> String {
        guard !plan.entries.isEmpty else { return source }

        var result = source
        let entries = plan.entries.sorted {
            if $0.methodName.count != $1.methodName.count {
                return $0.methodName.count > $1.methodName.count
            }
            return $0.typeName < $1.typeName
        }

        let propsByType = Dictionary(grouping: holderPropertyTypes, by: \.value)
            .mapValues { pairs in
                pairs.map(\.key).sorted { $0.count > $1.count }
            }

        for entry in entries {
            let typeName = entry.typeName
            let method = entry.methodName
            let escType = NSRegularExpression.escapedPattern(for: typeName)
            let escMethod = NSRegularExpression.escapedPattern(for: method)

            // KoClass.ko_sharedN.extra.ko_method( → KoClass.ko_method(
            let rootInstanceChain = "\(escType)(?:\\.[A-Za-z_][\\w]*)+\\.\(escMethod)\\("
            result = replaceAll(
                pattern: rootInstanceChain,
                in: result,
                with: "\(typeName).\(method)("
            )

            for prop in propsByType[typeName] ?? [] {
                let escProp = NSRegularExpression.escapedPattern(for: prop)
                let optionalPrefix = "(?:[A-Za-z_][\\w]*(?:\\.[A-Za-z_][\\w]*)*\\.)?"

                // …ko_holder.Self.ko_method( → KoClass.ko_method(
                let selfPattern = "\(optionalPrefix)\(escProp)\\.Self\\.\(escMethod)\\("
                result = replaceAll(
                    pattern: selfPattern,
                    in: result,
                    with: "\(typeName).\(method)("
                )

                // …ko_holder.ko_method( → KoClass.ko_method(
                let holderPattern = "\(optionalPrefix)\(escProp)\\.\(escMethod)\\("
                result = replaceAll(
                    pattern: holderPattern,
                    in: result,
                    with: "\(typeName).\(method)("
                )
            }
        }

        result = syncKernelHostShortcutsForStaticNested(
            source: result,
            entries: entries,
            kernelHostProperties: kernelHostProperties,
            nestedHolderLinks: nestedHolderLinks
        )

        return result
    }

    /// regroup 已把 `ko_host.ko_nested.ko_x` 收成 `ko_host.ko_x`，但 nested 方法改 static 后需落到实现类型。
    private static func syncKernelHostShortcutsForStaticNested(
        source: String,
        entries: [KoRegroupInstanceStaticCandidate],
        kernelHostProperties: [String: String],
        nestedHolderLinks: [KoRegroupInstanceStaticAnalyzer.NestedHolderLink]
    ) -> String {
        guard !nestedHolderLinks.isEmpty, !kernelHostProperties.isEmpty else { return source }
        var result = source
        for entry in entries {
            let escMethod = NSRegularExpression.escapedPattern(for: entry.methodName)
            for link in nestedHolderLinks where link.nestedTypeName == entry.typeName {
                for (kernelProp, outerType) in kernelHostProperties where outerType == link.outerTypeName {
                    let escProp = NSRegularExpression.escapedPattern(for: kernelProp)
                    let pattern = "KoKernel\\.ko_shared\\.\(escProp)\\.\(escMethod)\\("
                    result = replaceAll(
                        pattern: pattern,
                        in: result,
                        with: "\(entry.typeName).\(entry.methodName)("
                    )
                }
            }
        }
        return result
    }

    private static func replaceAll(pattern: String, in source: String, with replacement: String) -> String {
        guard let regex = try? NSRegularExpression(pattern: pattern, options: []) else { return source }
        let range = NSRange(source.startIndex..., in: source)
        return regex.stringByReplacingMatches(in: source, options: [], range: range, withTemplate: replacement)
    }
}
