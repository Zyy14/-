import Foundation

struct KoRegroupWrapReport {
    let seedLabel: String
    let seedValue: UInt64
    let dryRun: Bool
    let wrappedCount: Int
    let eligibleCount: Int
    let selectPercent: Int
    let modifiedFiles: Int
    let callSitesUpdated: Int
    let formattedFiles: Int
    let redirects: [String: String]

    func summaryText() -> String {
        var lines: [String] = []
        lines.append("KoAst func-wrapper report")
        lines.append("seed=\(seedLabel) seed_value=\(seedValue)")
        lines.append("mode=\(dryRun ? "dry-run" : "in-place")")
        lines.append(
            "wrap_percent=\(selectPercent) eligible=\(eligibleCount) wrapped=\(wrappedCount) "
                + "modified_files=\(modifiedFiles) call_sites_synced=\(callSitesUpdated) formatted=\(formattedFiles)"
        )
        if !redirects.isEmpty {
            lines.append("redirects=\(redirects.count)")
            for (orig, wrapper) in redirects.sorted(by: { $0.key < $1.key }) {
                lines.append("  \(orig) → \(wrapper)")
            }
        }
        return lines.joined(separator: "\n")
    }
}

enum KoRegroupWrapPassError: Error, CustomStringConvertible {
    case missingRestructureOutput

    var description: String {
        switch self {
        case .missingRestructureOutput:
            return "func-wrapper requires restructure output (KoR*.swift); run phase=restructure or restore backup first"
        }
    }
}

/// regroup 第 2 步（独立）：在 restructure 产物上插入 `ko_xNew`，调用点改调 New 并 sync 增参。
struct KoRegroupWrapPass {
    let seed: UInt64
    let seedLabel: String
    let inPlace: Bool
    let outputDirectory: URL

    init(
        seed: UInt64,
        seedLabel: String,
        inPlace: Bool = true,
        outputDirectory: URL? = nil
    ) {
        self.seed = seed
        self.seedLabel = seedLabel
        self.inPlace = inPlace
        self.outputDirectory = outputDirectory ?? KoRegroupPaths.coreOutputDirectory()
    }

    func run(paths: [URL]) throws -> KoRegroupWrapReport {
        let started = DispatchTime.now()
        let sourcePaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        let kernelURL = outputDirectory.appendingPathComponent("KoKernel.swift")
        guard FileManager.default.fileExists(atPath: kernelURL.path) else {
            throw KoRegroupWrapPassError.missingRestructureOutput
        }

        let kernelSource = try String(contentsOf: kernelURL, encoding: .utf8)
        let classes = KoRegroupExistingLayoutReader.readWrapClasses(
            directory: outputDirectory,
            kernelSource: kernelSource
        )
        guard !classes.isEmpty else {
            throw KoRegroupWrapPassError.missingRestructureOutput
        }

        var templateUsage = KoParamUseTemplateUsage(
            maxPerTemplate: KoAstConfig.shared.transformRegroup.paramUse.maxPerTemplateGroup
        )
        let plan = KoRegroupWrapPlanner.plan(
            classes: classes,
            seed: seed,
            templateUsage: &templateUsage
        )

        guard inPlace else {
            return KoRegroupWrapReport(
                seedLabel: seedLabel,
                seedValue: seed,
                dryRun: true,
                wrappedCount: plan.wrappedCount,
                eligibleCount: plan.eligibleCount,
                selectPercent: plan.selectPercent,
                modifiedFiles: 0,
                callSitesUpdated: 0,
                formattedFiles: 0,
                redirects: plan.redirects
            )
        }

        guard !plan.redirects.isEmpty else {
            logTiming(started: started, wrapped: 0, callSites: 0, note: "skipped (no redirects)")
            return KoRegroupWrapReport(
                seedLabel: seedLabel,
                seedValue: seed,
                dryRun: false,
                wrappedCount: plan.wrappedCount,
                eligibleCount: plan.eligibleCount,
                selectPercent: plan.selectPercent,
                modifiedFiles: 0,
                callSitesUpdated: 0,
                formattedFiles: 0,
                redirects: [:]
            )
        }

        let routingCatalog = KoRegroupRoutingCatalog.build(
            regroupRouting: plan.routing,
            kernelSource: kernelSource
        )

        var touchedURLs = Set<URL>()
        var modifiedFiles = 0
        modifiedFiles += try KoRegroupWrapApplicator.apply(
            directory: outputDirectory,
            classes: plan.classes,
            touchedURLs: &touchedURLs
        )

        let allFiles = try KoSourceFile.collectSwiftFiles(at: sourcePaths)
        let candidateFiles = KoRegroupWrapCallSync.candidateFiles(
            from: allFiles,
            redirects: plan.redirects
        )

        var callSitesUpdated = 0
        for file in candidateFiles {
            let updated = KoRegroupWrapCallSync.syncWithRoutingCatalog(
                source: file.text,
                fileName: file.relativePath,
                redirects: plan.redirects,
                wrapRouting: plan.routing,
                routingCatalog: routingCatalog
            )
            guard updated != file.text else { continue }
            try updated.write(to: file.url, atomically: true, encoding: .utf8)
            touchedURLs.insert(file.url.standardizedFileURL)
            callSitesUpdated += 1
        }

        KoCallSitePlanCatalog.invalidateBuildCache(for: outputDirectory)
        let postWrapCatalog = KoCallSitePlanCatalog.build(fromDirectory: outputDirectory, seed: seed)
        for file in candidateFiles {
            let source = try String(contentsOf: file.url, encoding: .utf8)
            let updated = KoRegroupRoutingCallArgumentSync.sync(
                source: source,
                fileName: file.relativePath,
                catalog: postWrapCatalog
            )
            guard updated != source else { continue }
            try updated.write(to: file.url, atomically: true, encoding: .utf8)
            touchedURLs.insert(file.url.standardizedFileURL)
            callSitesUpdated += 1
        }

        let formattedFiles = try KoSwiftSourceFormatter.formatSwiftFiles(at: Array(touchedURLs))
        logTiming(started: started, wrapped: plan.wrappedCount, callSites: callSitesUpdated)

        let batch = KoAstConfig.shared.transformRegroup.wrapBatch
        fputs(
            "KoAst func-wrapper: percent=\(plan.selectPercent) "
                + "(config \(batch.minSelectPercent)-\(batch.maxSelectPercent)) "
                + "wrapped=\(plan.wrappedCount)/\(plan.eligibleCount) "
                + "modified_files=\(modifiedFiles) call_sites=\(callSitesUpdated) "
                + "candidates=\(candidateFiles.count)/\(allFiles.count)\n",
            stderr
        )

        return KoRegroupWrapReport(
            seedLabel: seedLabel,
            seedValue: seed,
            dryRun: false,
            wrappedCount: plan.wrappedCount,
            eligibleCount: plan.eligibleCount,
            selectPercent: plan.selectPercent,
            modifiedFiles: modifiedFiles,
            callSitesUpdated: callSitesUpdated,
            formattedFiles: formattedFiles,
            redirects: plan.redirects
        )
    }

    private func logTiming(started: DispatchTime, wrapped: Int, callSites: Int, note: String? = nil) {
        let ms = Double(DispatchTime.now().uptimeNanoseconds - started.uptimeNanoseconds) / 1_000_000
        var line = String(format: "KoAst func-wrapper timing: %.0fms wrapped=%d call_sites=%d", ms, wrapped, callSites)
        if let note { line += " (\(note))" }
        fputs(line + "\n", stderr)
    }
}
