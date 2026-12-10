import Foundation

struct ControlFlowTransformPass {
    let seed: UInt64
    let seedLabel: String
    let inPlace: Bool
    let config: KoControlFlowTransformConfig

    init(
        seed: UInt64,
        seedLabel: String,
        inPlace: Bool = true,
        config: KoControlFlowTransformConfig = KoAstConfig.shared.transformControlFlow
    ) {
        self.seed = seed
        self.seedLabel = seedLabel
        self.inPlace = inPlace
        self.config = config
    }

    func run(paths: [URL]) throws -> KoControlFlowTransformReport {
        let targetPaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        let files = try KoSourceFile.collectSwiftFiles(at: targetPaths)

        var allSites: [KoControlFlowSite] = []
        for file in files {
            if file.relativePath.hasSuffix("KoDelegates.swift") { continue }
            allSites.append(contentsOf: KoControlFlowSiteCollector.collect(from: file))
        }

        var planner = KoControlFlowPlanner(seed: seed, config: config)
        let planResult = planner.buildPlans(from: allSites)
        let plans = planResult.plans

        var plansByFile: [String: [KoControlFlowPlan]] = [:]
        for plan in plans {
            plansByFile[plan.site.filePath, default: []].append(plan)
        }

        var modifiedFiles = 0
        var writtenFiles = 0
        var details: [String] = []

        for file in files {
            guard let filePlans = plansByFile[file.relativePath], !filePlans.isEmpty else { continue }
            guard let applied = KoControlFlowApplicator.apply(file: file, plans: filePlans) else { continue }
            var output = applied
            if inPlace {
                output = KoRegroupStaticSelfBindingRepair.repair(
                    source: output,
                    relativePath: file.relativePath
                )
            }
            modifiedFiles += 1
            if inPlace {
                try output.write(to: file.url, atomically: true, encoding: .utf8)
                writtenFiles += 1
            }
            for plan in filePlans {
                details.append(
                    "\(file.relativePath):\(plan.site.startLine) \(plan.site.methodName) "
                        + "\(plan.patternID.rawValue) \(plan.patternID.label)"
                )
            }
        }

        if inPlace, modifiedFiles > 0, KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            _ = try KoRegroupDelegateAccess.syncCoreDirectory()
        }

        return KoControlFlowTransformReport(
            seedLabel: seedLabel,
            seedValue: seed,
            dryRun: !inPlace,
            eligibleSites: planResult.eligibleCount,
            targetSites: planResult.targetCount,
            appliedSites: plans.count,
            skippedOverlap: planResult.skippedOverlap,
            skippedInvalid: planResult.skippedInvalid,
            modifiedFiles: modifiedFiles,
            writtenFiles: writtenFiles,
            details: details
        )
    }
}
