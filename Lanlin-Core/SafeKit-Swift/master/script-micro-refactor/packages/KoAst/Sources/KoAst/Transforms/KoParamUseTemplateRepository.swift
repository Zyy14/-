import Foundation

struct KoParamUseTemplateContext {
    let methodName: String
    let paramName: String
    let type: KoBasicParamType

    var storageKey: String {
        let shortMethod = methodName.hasPrefix("ko_") ? String(methodName.dropFirst(3)) : methodName
        return "\(shortMethod).\(paramName)"
    }
}

struct KoParamUseTemplateGroup: Equatable {
    let id: String
    let title: String
    /// Raw template lines per type (still contain `{name}` / `{storageKey}` placeholders).
    let bodiesByType: [KoBasicParamType: [String]]

    var supportedTypes: Set<KoBasicParamType> { Set(bodiesByType.keys) }

    func expandedLines(for type: KoBasicParamType, context: KoParamUseTemplateContext) -> [String] {
        guard let raw = bodiesByType[type] else { return [] }
        return raw.map { KoParamUseTemplateRepository.expand($0, context: context) }
    }
}

enum KoParamUseTemplateRepository {
    private static let fileNamePattern = try! NSRegularExpression(pattern: "^(T\\d+)_(.+)\\.txt$")

    static let shared: [KoParamUseTemplateGroup] = loadAll()

    /// Template group IDs enabled for transform (e.g. T01, T02). Edit after `transform param-templates`.
    static var enabledIDs: Set<String> = Set(shared.map(\.id))

    static func enabled(for type: KoBasicParamType) -> [KoParamUseTemplateGroup] {
        shared.filter { enabledIDs.contains($0.id) && $0.bodiesByType[type] != nil }
    }

    static func previewText(sampleMethod: String = "ko_example", sampleParam: String = "token") -> String {
        var lines: [String] = []
        lines.append("KoAst param-use templates (\(shared.count) groups, \(enabledIDs.count) enabled)")
        lines.append("Source: Resources/param_use_templates/*.txt")
        let cfg = KoAstConfig.shared.transformParams.paramUse
        lines.append("Each template group is used at most \(cfg.maxPerTemplateGroup) times per transform run (ko_ast_config.json).")
        lines.append("Per method with synthetic params: \(cfg.insertProbabilityPercent)% chance, ONE param at random.")
        lines.append("Placeholders: {name}, {method}, {storageKey}")
        lines.append("Storage: each insert randomly uses UserDefaults or ko_set/ko_get (50%).")
        lines.append("")
        for (index, group) in shared.enumerated() {
            let enabledMark = enabledIDs.contains(group.id) ? "ON " : "OFF"
            let types = KoBasicParamType.allCases
                .filter { group.bodiesByType[$0] != nil }
                .map(\.templateKey)
                .joined(separator: ", ")
            lines.append("[\(enabledMark)] \(group.id)")
            lines.append("  \(group.title)")
            lines.append("  types: \(types)")
            let sampleType = group.supportedTypes.sorted { $0.templateKey < $1.templateKey }.first ?? .int
            let ctx = KoParamUseTemplateContext(methodName: sampleMethod, paramName: sampleParam, type: sampleType)
            lines.append("  preview (\(sampleType.templateKey)):")
            for stmt in group.expandedLines(for: sampleType, context: ctx) {
                lines.append("    \(stmt)")
            }
            if index < shared.count - 1 { lines.append("") }
        }
        return lines.joined(separator: "\n")
    }

    // MARK: - Load

    private static func loadAll() -> [KoParamUseTemplateGroup] {
        var groups: [String: (title: String?, bodies: [KoBasicParamType: [String]])] = [:]
        for url in discoverTemplateFiles() {
            guard let parsed = parseFileName(url.lastPathComponent) else { continue }
            guard let type = KoBasicParamType(templateKey: parsed.typeKey) else { continue }
            let (title, body) = parseTemplateFile(at: url)
            var entry = groups[parsed.id] ?? (title: nil, bodies: [:])
            if entry.title == nil, let title { entry.title = title }
            entry.bodies[type] = body
            groups[parsed.id] = entry
        }
        return groups.keys.sorted().map { id in
            let entry = groups[id]!
            return KoParamUseTemplateGroup(
                id: id,
                title: entry.title ?? id,
                bodiesByType: entry.bodies
            )
        }
    }

    private static func discoverTemplateFiles() -> [URL] {
        var seen = Set<String>()
        var files: [URL] = []
        for directory in templateDirectoryURLs() {
            guard let names = try? FileManager.default.contentsOfDirectory(atPath: directory.path) else { continue }
            for name in names where name.hasSuffix(".txt") {
                guard seen.insert(name).inserted else { continue }
                files.append(directory.appendingPathComponent(name))
            }
        }
        return files.sorted { $0.lastPathComponent < $1.lastPathComponent }
    }

    private static func templateDirectoryURLs() -> [URL] {
        var urls: [URL] = []
        if let bundleRoot = Bundle.module.resourceURL {
            let nested = bundleRoot.appendingPathComponent("param_use_templates", isDirectory: true)
            if FileManager.default.fileExists(atPath: nested.path) {
                urls.append(nested)
            }
            urls.append(bundleRoot)
        }
        let sourceRelative = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .appendingPathComponent("Resources/param_use_templates", isDirectory: true)
        urls.append(sourceRelative)
        return urls
    }

    private static func parseFileName(_ name: String) -> (id: String, typeKey: String)? {
        let range = NSRange(name.startIndex..., in: name)
        guard let match = fileNamePattern.firstMatch(in: name, range: range),
              match.numberOfRanges == 3,
              let idRange = Range(match.range(at: 1), in: name),
              let typeRange = Range(match.range(at: 2), in: name) else {
            return nil
        }
        return (String(name[idRange]), String(name[typeRange]))
    }

    private static func parseTemplateFile(at url: URL) -> (title: String?, body: [String]) {
        guard let text = try? String(contentsOf: url, encoding: .utf8) else { return (nil, []) }
        var title: String?
        var body: [String] = []
        for line in text.components(separatedBy: .newlines) {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            if trimmed.isEmpty { continue }
            if trimmed.hasPrefix("# title:") {
                title = trimmed.dropFirst("# title:".count).trimmingCharacters(in: .whitespaces)
                continue
            }
            if trimmed.hasPrefix("#") { continue }
            body.append(line)
        }
        return (title, body)
    }

    static func expand(_ line: String, context: KoParamUseTemplateContext) -> String {
        line
            .replacingOccurrences(of: "{name}", with: context.paramName)
            .replacingOccurrences(of: "{method}", with: context.methodName)
            .replacingOccurrences(of: "{storageKey}", with: context.storageKey)
    }
}

struct KoParamUseTemplateUsage {
    let maxPerTemplate: Int

    private var counts: [String: Int] = [:]

    init(maxPerTemplate: Int) {
        self.maxPerTemplate = max(1, maxPerTemplate)
    }

    func usageCount(for templateID: String) -> Int {
        counts[templateID, default: 0]
    }

    func remainingCount(for templateID: String) -> Int {
        max(0, maxPerTemplate - usageCount(for: templateID))
    }

    /// Whether this template group (T01, T02, …) can still be picked.
    func canUseTemplate(id: String) -> Bool {
        usageCount(for: id) < maxPerTemplate
    }

    /// Any enabled template group still under the per-group cap for this param type.
    func hasAvailableTemplate(for type: KoBasicParamType) -> Bool {
        KoParamUseTemplateRepository.enabled(for: type).contains { canUseTemplate(id: $0.id) }
    }

    /// All enabled template groups have reached the usage cap.
    var isFullyExhausted: Bool {
        KoParamUseTemplateRepository.shared
            .filter { KoParamUseTemplateRepository.enabledIDs.contains($0.id) }
            .allSatisfy { !canUseTemplate(id: $0.id) }
    }

    var usageSummary: String {
        KoParamUseTemplateRepository.shared
            .map { "\($0.id)=\(usageCount(for: $0.id))/\(maxPerTemplate)" }
            .joined(separator: ", ")
    }

    mutating func pickLines(
        methodName: String,
        type: KoBasicParamType,
        paramName: String,
        koReceiver: String = "",
        rng: inout KoSeededRNG
    ) -> [String] {
        let candidates = KoParamUseTemplateRepository.enabled(for: type).filter {
            canUseTemplate(id: $0.id)
        }
        guard !candidates.isEmpty else { return [] }
        let group = candidates[rng.nextInt(upperBound: candidates.count)]
        let ctx = KoParamUseTemplateContext(methodName: methodName, paramName: paramName, type: type)
        let expanded = group.expandedLines(for: type, context: ctx)
        guard !expanded.isEmpty else { return [] }
        let channel = KoParamUseStorageChannel.pick(rng: &rng, koReceiver: koReceiver)
        let lines = channel.apply(to: expanded)
        counts[group.id, default: 0] += 1
        return lines
    }
}

extension KoBasicParamType {
    init?(typeText: String) {
        switch typeText {
        case "Int": self = .int
        case "String": self = .string
        case "Bool": self = .bool
        case "Double": self = .double
        case "UInt": self = .uint
        case "CGFloat": self = .cgFloat
        default: return nil
        }
    }

    init?(templateKey: String) {
        switch templateKey {
        case "int": self = .int
        case "string": self = .string
        case "bool": self = .bool
        case "double": self = .double
        case "uint": self = .uint
        case "cgfloat": self = .cgFloat
        default: return nil
        }
    }
}
