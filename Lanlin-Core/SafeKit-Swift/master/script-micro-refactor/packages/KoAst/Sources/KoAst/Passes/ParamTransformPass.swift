import Foundation
import SwiftSyntax

struct KoParamTransformReport {
    let seedLabel: String
    let seedValue: UInt64
    let phase: KoParamTransformPhase
    let dryRun: Bool
    let transformedMethods: Int
    let modifiedFiles: Int
    let writtenFiles: Int
    let callSiteSyncFiles: Int
    let plans: [String: KoParamTransformPlan]
    let templateUsage: KoParamUseTemplateUsage?
    let plannerStats: KoParamTransformPlannerStats?

    func summaryText() -> String {
        var lines: [String] = []
        lines.append("KoAst param transform report")
        lines.append("seed=\(seedLabel) seed_value=\(seedValue) phase=\(phase.rawValue)")
        lines.append("mode=\(dryRun ? "dry-run" : "in-place")")
        lines.append("transformed_methods=\(transformedMethods) modified_files=\(modifiedFiles) written_files=\(writtenFiles)")
        lines.append("call_site_sync_files=\(callSiteSyncFiles)")
        let batchPlans = plans.values.filter(\.isPriorityBatch).count
        let wrapPlans = plans.values.filter { if case .wrap = $0.mode { return true }; return false }.count
        if let stats = plannerStats {
            if phase == .wrap {
                lines.append(
                    "wrap_eligible_methods=\(stats.wrapEligibleCount) wrap_picked_this_run=\(stats.wrapPickedCount ?? 0)"
                )
            } else if phase == .rename {
                lines.append(
                    "rename_eligible_methods=\(stats.renameEligibleCount ?? 0) rename_picked_this_run=\(stats.renamePickedCount ?? 0)"
                )
            } else if phase == .augment {
                lines.append(
                    "augment_eligible_methods=\(stats.augmentEligibleCount ?? 0) augment_picked_this_run=\(stats.augmentPickedCount ?? 0)"
                )
            } else if phase == .shuffle {
                lines.append(
                    "shuffle_eligible_methods=\(stats.shuffleEligibleCount ?? 0) shuffle_picked_this_run=\(stats.shufflePickedCount ?? 0)"
                )
            } else {
                lines.append(
                    "wrap_eligible_methods=\(stats.wrapEligibleCount) priority_batch_size=\(stats.priorityBatchCount)"
                )
            }
        }
        if phase == .wrap {
            lines.append("wrap_only=true (no augment/shuffle; other ko_* methods unchanged)")
        } else if phase == .augment {
            lines.append("augment_only=true (random pick then one-by-one; skips bundle-wrapped methods)")
        } else if phase == .rename {
            lines.append("rename_only=true (random pick then relabel; skips bundle-wrapped methods)")
        } else if phase == .shuffle {
            lines.append("shuffle_only=true (skips bundle-wrapped methods; reorder only)")
        }
        lines.append("priority_batch_plans=\(batchPlans) wrap_plans=\(wrapPlans)")
        if let templateUsage {
            lines.append("param_use_templates: \(templateUsage.usageSummary)")
        }
        lines.append("")
        for name in plans.keys.sorted() {
            guard let plan = plans[name] else { continue }
            let synthetic = plan.params.filter(\.isSynthetic).count
            let modeText: String
            switch plan.mode {
            case .unchanged: modeText = "unchanged"
            case .augment: modeText = "augment"
            case .wrap(let kind): modeText = "wrap(\(kind.rawValue))"
            case .syncSignature: modeText = "syncSignature"
            }
            let batchMark = plan.isPriorityBatch ? " batch" : ""
            lines.append("\(name): mode=\(modeText)\(batchMark) params=\(plan.params.count) synthetic=\(synthetic)")
        }
        return lines.joined(separator: "\n")
    }
}

struct ParamTransformPass {
    let seed: UInt64
    let seedLabel: String
    let inPlace: Bool
    let phase: KoParamTransformPhase

    init(
        seed: UInt64,
        seedLabel: String,
        inPlace: Bool = true,
        phase: KoParamTransformPhase = .full
    ) {
        self.seed = seed
        self.seedLabel = seedLabel
        self.inPlace = inPlace
        self.phase = phase
    }

    func run(paths: [URL]) throws -> KoParamTransformReport {
        if phase == .full {
            fputs(
                "KoAst warning: params phase=full (legacy one-shot rename+augment+shuffle). "
                    + "For stepwise debugging use --phase wrap, rename, augment, shuffle.\n",
                stderr
            )
        } else if phase == .wrap {
            fputs(
                "KoAst params phase=wrap: only randomly picked methods get one bundle param (internal name `bundle`). "
                    + "Run `git restore` on ios/Runner/src first if you see augment-style labels (e.g. info:radius:menu:).\n",
                stderr
            )
        } else if phase == .rename {
            fputs(
                "KoAst params phase=rename: randomly pick methods, then relabel external parameter names only. "
                    + "Skips methods already bundle-wrapped.\n",
                stderr
            )
        } else if phase == .augment {
            fputs(
                "KoAst params phase=augment: randomly pick methods, then augment one-by-one with call-site sync. "
                    + "Skips bundle-wrapped / regroup synthetic-wrapped methods.\n",
                stderr
            )
        } else if phase == .shuffle {
            fputs(
                "KoAst params phase=shuffle: randomly pick methods (regular params≥2), then shuffle one-by-one. "
                    + "Skips bundle-wrapped methods; closure params stay at end.\n",
                stderr
            )
        }
        let outputPaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        let filesToWrite = try KoSourceFile.collectSwiftFiles(at: outputPaths)
        let indexPaths = KoSourceFile.defaultSourceURLs()
        let filesToIndex = try KoSourceFile.collectSwiftFiles(at: indexPaths)
        let allMethods = collectMethods(from: filesToIndex)
        let planner = KoParamTransformPlanner(seed: seed)
        let buildResult = planner.buildPlans(from: allMethods, phase: phase)
        let catalog = buildResult.catalog
        let plannerStats = buildResult.stats

        var modifiedFiles = 0
        var writtenFiles = 0
        var callSiteSyncFiles = 0

        if phase == .augment, inPlace, !buildResult.plans.isEmpty {
            let incremental = try runAugmentIncremental(
                outputPaths: outputPaths,
                plans: buildResult.plans
            )
            modifiedFiles = incremental.modifiedFiles
            writtenFiles = incremental.writtenFiles
            callSiteSyncFiles = incremental.callSiteSyncFiles
        } else if phase == .shuffle, inPlace, !buildResult.plans.isEmpty {
            let incremental = try runShuffleIncremental(
                outputPaths: outputPaths,
                plans: buildResult.plans
            )
            modifiedFiles = incremental.modifiedFiles
            writtenFiles = incremental.writtenFiles
            callSiteSyncFiles = incremental.callSiteSyncFiles
        } else {
            for file in filesToWrite {
                let tree = KoSyntaxParser.parse(file: file)
                let rewriter = KoParamTransformRewriter(sourceFile: file, catalog: catalog)
                let rewritten = rewriter.visit(tree)
                let text = KoSwiftSourceFormatter.formatRunnerBaseline(rewritten.description)
                guard text != file.text else { continue }
                modifiedFiles += 1
                if inPlace {
                    try text.write(to: file.url, atomically: true, encoding: .utf8)
                    writtenFiles += 1
                }
            }

            // 声明改写后同步调用点：先按当次 plan（rename/augment/shuffle）。
            // wrap / rename 仅改 label 或 bundle，不做第二轮全量 signature sync，避免误填字面量。
            if inPlace, !buildResult.plans.isEmpty {
                callSiteSyncFiles = try KoCallSiteSyncPass(inPlace: true, seed: nil)
                    .run(paths: outputPaths, catalog: buildResult.catalog)
                switch phase {
                case .full:
                    callSiteSyncFiles += try KoCallSiteSyncPass(inPlace: true, seed: nil)
                        .run(paths: outputPaths, catalog: nil)
                case .wrap, .rename, .augment, .shuffle:
                    break
                }
            }
        }

        return KoParamTransformReport(
            seedLabel: seedLabel,
            seedValue: seed,
            phase: phase,
            dryRun: !inPlace,
            transformedMethods: buildResult.plans.count,
            modifiedFiles: modifiedFiles,
            writtenFiles: writtenFiles,
            callSiteSyncFiles: callSiteSyncFiles,
            plans: buildResult.plans,
            templateUsage: buildResult.templateUsage,
            plannerStats: plannerStats
        )
    }

    private struct AugmentIncrementalResult {
        let modifiedFiles: Int
        let writtenFiles: Int
        let callSiteSyncFiles: Int
    }

    /// augment：先随机抽方法，再逐个改声明 + 同步调用点（便于定位失败方法）。
    private func runAugmentIncremental(
        outputPaths: [URL],
        plans: [String: KoParamTransformPlan]
    ) throws -> AugmentIncrementalResult {
        let sortedPlans = plans.values.sorted {
            if $0.methodName != $1.methodName { return $0.methodName < $1.methodName }
            if $0.isStatic != $1.isStatic { return $0.isStatic && !$1.isStatic }
            return $0.params.count < $1.params.count
        }
        var modifiedPaths = Set<String>()
        var writtenFiles = 0
        var callSiteSyncFiles = 0

        for plan in sortedPlans {
            let syntheticCount = plan.params.filter(\.isSynthetic).count
            fputs(
                "KoAst augment [\(plan.methodName)]: synthetic+\(syntheticCount) params=\(plan.params.count)\n",
                stderr
            )
            let singleCatalog = KoCallSitePlanCatalog(byName: [plan.methodName: [plan]])
            let files = try KoSourceFile.collectSwiftFiles(at: outputPaths)
            for file in files {
                let tree = KoSyntaxParser.parse(file: file)
                let rewriter = KoParamTransformRewriter(sourceFile: file, catalog: singleCatalog)
                let rewritten = rewriter.visit(tree)
                let text = KoSwiftSourceFormatter.formatRunnerBaseline(rewritten.description)
                guard text != file.text else { continue }
                modifiedPaths.insert(file.url.path)
                try text.write(to: file.url, atomically: true, encoding: .utf8)
                writtenFiles += 1
            }
            callSiteSyncFiles += try KoCallSiteSyncPass(inPlace: true, seed: nil)
                .run(paths: outputPaths, catalog: singleCatalog)
        }

        return AugmentIncrementalResult(
            modifiedFiles: modifiedPaths.count,
            writtenFiles: writtenFiles,
            callSiteSyncFiles: callSiteSyncFiles
        )
    }

    /// shuffle：先随机抽方法，再逐个改声明 + 同步调用点（便于定位失败方法）。
    private func runShuffleIncremental(
        outputPaths: [URL],
        plans: [String: KoParamTransformPlan]
    ) throws -> AugmentIncrementalResult {
        let sortedPlans = plans.values.sorted {
            if $0.methodName != $1.methodName { return $0.methodName < $1.methodName }
            if $0.isStatic != $1.isStatic { return $0.isStatic && !$1.isStatic }
            return $0.params.count < $1.params.count
        }
        var modifiedPaths = Set<String>()
        var writtenFiles = 0
        var callSiteSyncFiles = 0

        for plan in sortedPlans {
            fputs(
                "KoAst shuffle [\(plan.methodName)]: params=\(plan.params.count)\n",
                stderr
            )
            let singleCatalog = KoCallSitePlanCatalog(byName: [plan.methodName: [plan]])
            let files = try KoSourceFile.collectSwiftFiles(at: outputPaths)
            for file in files {
                let tree = KoSyntaxParser.parse(file: file)
                let rewriter = KoParamTransformRewriter(sourceFile: file, catalog: singleCatalog)
                let rewritten = rewriter.visit(tree)
                let text = KoSwiftSourceFormatter.formatRunnerBaseline(rewritten.description)
                guard text != file.text else { continue }
                modifiedPaths.insert(file.url.path)
                try text.write(to: file.url, atomically: true, encoding: .utf8)
                writtenFiles += 1
            }
            callSiteSyncFiles += try KoCallSiteSyncPass(inPlace: true, seed: nil)
                .run(paths: outputPaths, catalog: singleCatalog)
        }

        return AugmentIncrementalResult(
            modifiedFiles: modifiedPaths.count,
            writtenFiles: writtenFiles,
            callSiteSyncFiles: callSiteSyncFiles
        )
    }

    private func collectMethods(from files: [KoSourceFile]) -> [KoCollectedMethod] {
        var all: [KoCollectedMethod] = []
        let collector = KoParamMethodCollector()
        for file in files {
            if file.relativePath.hasSuffix("KoDelegates.swift") { continue }
            let tree = KoSyntaxParser.parse(file: file)
            all.append(contentsOf: collector.collect(tree: tree, file: file.relativePath))
        }
        return all
    }
}
