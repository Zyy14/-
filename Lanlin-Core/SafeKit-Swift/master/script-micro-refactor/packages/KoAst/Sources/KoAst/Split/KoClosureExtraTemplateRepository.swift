import Foundation

struct KoClosureExtraTemplateContext {
    let blockID: String
    let helperName: String
    let closureName: String
    let paramName: String
    let type: KoBasicParamType

    var storageKey: String {
        let shortHelper = helperName.hasPrefix("ko_") ? String(helperName.dropFirst(3)) : helperName
        return "\(blockID).\(shortHelper).\(paramName)"
    }
}

struct KoClosureExtraTemplateGroup: Equatable {
    let id: String
    let title: String
    let bodiesByType: [KoBasicParamType: [String]]
    let sideEffectChannel: KoClosureExtraSideEffectChannel

    var supportedTypes: Set<KoBasicParamType> { Set(bodiesByType.keys) }

    func expandedLines(for type: KoBasicParamType, context: KoClosureExtraTemplateContext) -> [String] {
        guard let raw = bodiesByType[type] else { return [] }
        return raw.map { KoClosureExtraTemplateRepository.expand($0, context: context) }
    }
}

enum KoClosureExtraTemplateRepository {
    private static let fileNamePattern = try! NSRegularExpression(pattern: "^([CNF]\\d+)_(.+)\\.txt$")

    static let shared: [KoClosureExtraTemplateGroup] = loadAll()

    static var enabledIDs: Set<String> = Set(shared.map(\.id))

    static func enabled(
        for type: KoBasicParamType,
        channel: KoClosureExtraSideEffectChannel? = nil
    ) -> [KoClosureExtraTemplateGroup] {
        shared.filter { group in
            enabledIDs.contains(group.id)
                && group.bodiesByType[type] != nil
                && (channel == nil || group.sideEffectChannel == channel)
        }
    }

    static func previewText(
        sampleBlock: String = "page_prep",
        sampleHelper: String = "ko_webSetupUIWebLayout",
        sampleClosure: String = "webSetupUIWebLayout",
        sampleParam: String = "token"
    ) -> String {
        var lines: [String] = []
        lines.append("KoAst closure-extra templates (\(shared.count) groups, \(enabledIDs.count) enabled)")
        lines.append("Source: Resources/closure_extra_templates/*.txt")
        let cfg = KoAstConfig.shared.transformSplit.closureExtraParamUse
        lines.append("Each group used at most \(cfg.maxPerTemplateGroup) times per split run.")
        lines.append("When a closure gets an extra param: \(cfg.insertProbabilityPercent)% chance to pick ONE template.")
        lines.append("Side-effect channels (random): C=UserDefaults N=Notification F=FileManager")
        lines.append("Placeholders: {name}, {block}, {helper}, {closure} (展开为 _ 前缀 closure 名)")
        lines.append("")
        for (index, group) in shared.enumerated() {
            let enabledMark = enabledIDs.contains(group.id) ? "ON " : "OFF"
            let types = KoBasicParamType.allCases
                .filter { group.bodiesByType[$0] != nil }
                .map(\.templateKey)
                .joined(separator: ", ")
            lines.append("[\(enabledMark)] \(group.id) [\(group.sideEffectChannel.label)]")
            lines.append("  \(group.title)")
            lines.append("  types: \(types)")
            let sampleType = group.supportedTypes.sorted { $0.templateKey < $1.templateKey }.first ?? .int
            let ctx = KoClosureExtraTemplateContext(
                blockID: sampleBlock,
                helperName: sampleHelper,
                closureName: sampleClosure,
                paramName: sampleParam,
                type: sampleType
            )
            lines.append("  preview (\(sampleType.templateKey)):")
            for stmt in group.expandedLines(for: sampleType, context: ctx) {
                lines.append("    \(stmt)")
            }
            if index < shared.count - 1 { lines.append("") }
        }
        return lines.joined(separator: "\n")
    }

    // MARK: - Load

    private static func loadAll() -> [KoClosureExtraTemplateGroup] {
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
            return KoClosureExtraTemplateGroup(
                id: id,
                title: entry.title ?? id,
                bodiesByType: entry.bodies,
                sideEffectChannel: KoClosureExtraSideEffectChannel.from(groupID: id) ?? .userDefaults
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
            let nested = bundleRoot.appendingPathComponent("closure_extra_templates", isDirectory: true)
            if FileManager.default.fileExists(atPath: nested.path) {
                urls.append(nested)
            }
        }
        let sourceRelative = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .appendingPathComponent("Resources/closure_extra_templates", isDirectory: true)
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

    static func expand(_ line: String, context: KoClosureExtraTemplateContext) -> String {
        line
            .replacingOccurrences(of: "{name}", with: context.paramName)
            .replacingOccurrences(of: "{block}", with: context.blockID)
            .replacingOccurrences(of: "{helper}", with: context.helperName)
            .replacingOccurrences(
                of: "{closure}",
                with: KoClosureExtraSideEffectGenerator.underscoredKey(context.closureName)
            )
            .replacingOccurrences(of: "{storageKey}", with: context.storageKey)
    }
}

struct KoClosureExtraTemplateUsage {
    let maxPerTemplate: Int
    private var counts: [String: Int] = [:]

    init(maxPerTemplate: Int) {
        self.maxPerTemplate = max(1, maxPerTemplate)
    }

    func usageCount(for templateID: String) -> Int {
        counts[templateID, default: 0]
    }

    func canUseTemplate(id: String) -> Bool {
        usageCount(for: id) < maxPerTemplate
    }

    func hasAvailableTemplate(for type: KoBasicParamType) -> Bool {
        for channel in KoClosureExtraSideEffectChannel.allCases {
            if channel == .notification { return true }
            if KoClosureExtraTemplateRepository.enabled(for: type, channel: channel)
                .contains(where: { canUseTemplate(id: $0.id) }) {
                return true
            }
        }
        return false
    }

    var isFullyExhausted: Bool {
        KoClosureExtraTemplateRepository.shared
            .filter { KoClosureExtraTemplateRepository.enabledIDs.contains($0.id) }
            .allSatisfy { !canUseTemplate(id: $0.id) }
    }

    var usageSummary: String {
        KoClosureExtraTemplateRepository.shared
            .map { "\($0.id)=\(usageCount(for: $0.id))/\(maxPerTemplate)" }
            .joined(separator: ", ")
    }

    mutating func pickLines(
        blockID: String,
        helperName: String,
        closureName: String,
        type: KoBasicParamType,
        paramName: String,
        rng: inout KoSeededRNG
    ) -> [String] {
        let channelOrder = rng.shuffled(KoClosureExtraSideEffectChannel.allCases)
        for channel in channelOrder {
            if channel == .notification {
                let lines = KoClosureExtraSideEffectGenerator.notificationLines(
                    closureName: closureName,
                    paramName: paramName,
                    typeText: type.typeText,
                    rng: &rng
                )
                guard !lines.isEmpty else { continue }
                return lines
            }
            let candidates = KoClosureExtraTemplateRepository.enabled(for: type, channel: channel).filter {
                canUseTemplate(id: $0.id)
            }
            guard !candidates.isEmpty else { continue }
            let group = candidates[rng.nextInt(upperBound: candidates.count)]
            let ctx = KoClosureExtraTemplateContext(
                blockID: blockID,
                helperName: helperName,
                closureName: closureName,
                paramName: paramName,
                type: type
            )
            let lines = group.expandedLines(for: type, context: ctx)
            guard !lines.isEmpty else { continue }
            counts[group.id, default: 0] += 1
            return lines
        }
        return []
    }
}
