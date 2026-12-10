import Foundation

struct KoRegroupInstanceStaticReport {
    let seedLabel: String
    let seedValue: UInt64
    let dryRun: Bool
    let eligibleCount: Int
    let pickedCount: Int
    let selectPercent: Int
    let declarationFilesModified: Int
    let callSitesUpdated: Int
    let formattedFiles: Int
    let pickedMethods: [KoRegroupInstanceStaticCandidate]

    func summaryText() -> String {
        var lines: [String] = []
        lines.append("KoAst instance-static report")
        lines.append("seed=\(seedLabel) seed_value=\(seedValue)")
        lines.append("mode=\(dryRun ? "dry-run" : "in-place")")
        lines.append(
            "select_percent=\(selectPercent) eligible=\(eligibleCount) picked=\(pickedCount) "
                + "decl_files=\(declarationFilesModified) call_sites=\(callSitesUpdated) formatted=\(formattedFiles)"
        )
        for item in pickedMethods.sorted(by: { $0.typeName == $1.typeName ? $0.methodName < $1.methodName : $0.typeName < $1.typeName }) {
            lines.append("  \(item.typeName).\(item.methodName)")
        }
        return lines.joined(separator: "\n")
    }
}

enum KoRegroupInstanceStaticPassError: Error, CustomStringConvertible {
    case missingRestructureOutput

    var description: String {
        switch self {
        case .missingRestructureOutput:
            return "instance-static requires restructure output (KoR*.swift); run regroup --phase restructure first"
        }
    }
}

/// regroup 末尾：随机将部分无实例状态依赖的 KoR holder 方法改为 `static`，调用点插入 `.Self`。
struct KoRegroupInstanceStaticPass {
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

    func run(paths: [URL]) throws -> KoRegroupInstanceStaticReport {
        let sourcePaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        let kernelURL = outputDirectory.appendingPathComponent("KoKernel.swift")
        guard FileManager.default.fileExists(atPath: kernelURL.path) else {
            throw KoRegroupInstanceStaticPassError.missingRestructureOutput
        }

        let planResult = KoRegroupInstanceStaticPlanner.plan(directory: outputDirectory, seed: seed)

        guard inPlace else {
            return KoRegroupInstanceStaticReport(
                seedLabel: seedLabel,
                seedValue: seed,
                dryRun: true,
                eligibleCount: planResult.eligibleCount,
                pickedCount: planResult.picked.count,
                selectPercent: planResult.selectPercent,
                declarationFilesModified: 0,
                callSitesUpdated: 0,
                formattedFiles: 0,
                pickedMethods: planResult.picked
            )
        }

        guard !planResult.plan.entries.isEmpty else {
            fputs(
                "KoAst instance-static: skipped (eligible=\(planResult.eligibleCount) picked=0)\n",
                stderr
            )
            return KoRegroupInstanceStaticReport(
                seedLabel: seedLabel,
                seedValue: seed,
                dryRun: false,
                eligibleCount: planResult.eligibleCount,
                pickedCount: 0,
                selectPercent: planResult.selectPercent,
                declarationFilesModified: 0,
                callSitesUpdated: 0,
                formattedFiles: 0,
                pickedMethods: []
            )
        }

        var touchedURLs = Set<URL>()
        let declModified = try KoRegroupInstanceStaticApplicator.apply(
            directory: outputDirectory,
            plan: planResult.plan,
            touchedURLs: &touchedURLs
        )

        let allFiles = try KoSourceFile.collectSwiftFiles(at: sourcePaths)
        var callSitesUpdated = 0
        for file in allFiles {
            let updated = KoRegroupInstanceStaticCallSync.sync(
                source: file.text,
                fileName: file.relativePath,
                plan: planResult.plan,
                holderPropertyTypes: planResult.holderPropertyTypes,
                kernelHostProperties: planResult.kernelHostProperties,
                nestedHolderLinks: planResult.nestedHolderLinks
            )
            guard updated != file.text else { continue }
            try updated.write(to: file.url, atomically: true, encoding: .utf8)
            touchedURLs.insert(file.url.standardizedFileURL)
            callSitesUpdated += 1
        }

        let formattedFiles = try KoSwiftSourceFormatter.formatSwiftFiles(at: Array(touchedURLs))

        fputs(
            "KoAst instance-static: percent=\(planResult.selectPercent) "
                + "picked=\(planResult.picked.count)/\(planResult.eligibleCount) "
                + "decl_files=\(declModified) call_sites=\(callSitesUpdated)\n",
            stderr
        )

        return KoRegroupInstanceStaticReport(
            seedLabel: seedLabel,
            seedValue: seed,
            dryRun: false,
            eligibleCount: planResult.eligibleCount,
            pickedCount: planResult.picked.count,
            selectPercent: planResult.selectPercent,
            declarationFilesModified: declModified,
            callSitesUpdated: callSitesUpdated,
            formattedFiles: formattedFiles,
            pickedMethods: planResult.picked
        )
    }
}
