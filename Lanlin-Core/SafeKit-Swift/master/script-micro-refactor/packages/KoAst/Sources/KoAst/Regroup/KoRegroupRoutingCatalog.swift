import Foundation

/// 工程约定：`ko_*` 方法名全局唯一（无重载）。regroup 结束后构建 definitive routing。
enum KoRegroupRoutingCatalog {
    static func build(
        regroupRouting: [String: KoRegroupMethodRoute],
        kernelSource: String
    ) -> [String: KoRegroupMethodRoute] {
        var routing = regroupRouting
        for method in scanDeclaredMethods(in: kernelSource) {
            guard routing[method] == nil else { continue }
            routing[method] = KoRegroupMethodRoute(
                methodName: method,
                className: "KoKernel",
                accessPath: "KoKernel.ko_shared",
                form: .singleton,
                wrapStyle: .direct,
                syntheticParams: [],
                originalParams: []
            )
        }
        return routing
    }

    private static func scanDeclaredMethods(in source: String) -> [String] {
        guard let regex = try? NSRegularExpression(pattern: #"func (ko_[A-Za-z0-9_]+)\("#) else {
            return []
        }
        let ns = source as NSString
        return regex.matches(in: source, range: NSRange(location: 0, length: ns.length)).compactMap { match in
            guard match.numberOfRanges > 1, let range = Range(match.range(at: 1), in: source) else { return nil }
            let name = String(source[range])
            return name.hasSuffix("Impl") ? nil : name
        }
    }
}
