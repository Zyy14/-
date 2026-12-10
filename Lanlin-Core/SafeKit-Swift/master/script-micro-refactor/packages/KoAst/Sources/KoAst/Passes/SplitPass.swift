import Foundation

struct SplitPass {
    let seed: UInt64
    let seedLabel: String
    let inPlace: Bool
    let config: KoSplitTransformConfig

    init(
        seed: UInt64,
        seedLabel: String,
        inPlace: Bool = true,
        config: KoSplitTransformConfig = KoAstConfig.shared.transformSplit
    ) {
        self.seed = seed
        self.seedLabel = seedLabel
        self.inPlace = inPlace
        self.config = config
    }

    func run(paths: [URL]) throws -> KoSplitTransformReport {
        let targetPaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        let files = try KoSourceFile.collectSwiftFiles(at: targetPaths)

        var allBlocks: [KoSplitBlock] = []
        var functionsByFile: [String: [KoSplitFunctionSpan]] = [:]

        for file in files {
            if file.relativePath.hasSuffix("KoDelegates.swift") { continue }
            let functions = KoSplitFunctionIndex.collect(from: file)
            functionsByFile[file.relativePath] = functions
            allBlocks.append(contentsOf: KoSplitCommentParser.parseBlocks(in: file, functions: functions))
        }

        let splittableBlocks = allBlocks.filter { block in
            guard let file = files.first(where: { $0.relativePath == block.filePath }),
                  let function = KoSplitFunctionIndex.enclosingFunction(
                      in: functionsByFile[block.filePath] ?? [],
                      startMarkerLine: block.startMarkerLine,
                      endMarkerLine: block.endMarkerLine
                  ) else {
                return true
            }
            let lines = file.text.components(separatedBy: "\n")
            let start = min(max(block.endMarkerLine, 0), lines.count)
            let end = min(max(function.endLine - 1, start), lines.count)
            let downstream = start < end ? lines[start..<end].joined(separator: "\n") : ""
            return !KoSplitDependency.downstreamUsesLocalBindings(block: block, downstream: downstream)
        }

        var planner = KoSplitPlanner(seed: seed, config: config)
        let planResult = planner.buildPlans(from: splittableBlocks)
        let plans = planResult.plans

        var plansByFile: [String: [KoSplitPlan]] = [:]
        for plan in plans {
            plansByFile[plan.block.filePath, default: []].append(plan)
        }

        var modifiedFiles = 0
        var writtenFiles = 0
        var details: [String] = []
        var methodCount = 0
        var closureCount = 0

        for file in files {
            guard let filePlans = plansByFile[file.relativePath], !filePlans.isEmpty else { continue }
            let functions = functionsByFile[file.relativePath] ?? []
            guard let applied = KoSplitApplier.apply(file: file, plans: filePlans, functions: functions) else {
                continue
            }
            let formatted = KoSwiftSourceFormatter.formatRunnerBaseline(applied.text)
            guard formatted != file.text else { continue }
            modifiedFiles += 1
            if inPlace {
                try formatted.write(to: file.url, atomically: true, encoding: .utf8)
                writtenFiles += 1
            }
            for plan in filePlans {
                let style = plan.style == .method ? "method" : "closure"
                if plan.style == .method { methodCount += 1 } else { closureCount += 1 }
                let extra = plan.extraClosureParam.map {
                    if $0.useStatements.isEmpty {
                        return " +extra(\($0.name):\($0.typeText))"
                    }
                    return " +extra(\($0.name):\($0.typeText)+tpl)"
                } ?? ""
                details.append(
                    "\(file.relativePath):\(plan.block.startMarkerLine) \(plan.block.methodName).\(plan.block.id) -> \(style)\(extra)"
                )
            }
        }

        return KoSplitTransformReport(
            seedLabel: seedLabel,
            seedValue: seed,
            dryRun: !inPlace,
            eligibleBlocks: planResult.eligibleCount,
            targetBlocks: planResult.targetCount,
            selectedBlocks: plans.count,
            methodSplits: methodCount,
            closureSplits: closureCount,
            modifiedFiles: modifiedFiles,
            writtenFiles: writtenFiles,
            details: details,
            closureExtraTemplateSummary: planResult.closureExtraTemplateSummary
        )
    }
}
