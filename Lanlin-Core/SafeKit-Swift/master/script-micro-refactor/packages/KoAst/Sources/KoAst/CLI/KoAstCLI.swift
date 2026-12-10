import Foundation

struct KoAstCLI {
    enum Command: String {
        case analyze
        case transform
        case help
    }

    func run() throws {
        let args = Array(CommandLine.arguments.dropFirst())
        guard let commandRaw = args.first else {
            printUsage()
            return
        }

        if commandRaw == Command.transform.rawValue {
            try runTransform(args: Array(args.dropFirst()))
            return
        }

        let command = Command(rawValue: commandRaw) ?? .help
        let paths = resolvePaths(from: ArraySlice(args.dropFirst()))

        switch command {
        case .analyze:
            let rules = try KoSkipRuleLoader.loadDefault()
            let pass = AnalyzePass(skipRules: rules)
            let report = try pass.run(paths: paths)
            print(report.summaryText())
        case .help, .transform:
            printUsage()
        }
    }

    private func runTransform(args: [String]) throws {
        guard let subcommand = args.first else {
            printUsage()
            return
        }

        switch subcommand {
        case "params":
            let options = TransformOptions(args: Array(args.dropFirst()))
            let paths = resolvePaths(from: options.paths.isEmpty ? [] : ArraySlice(options.paths))
            let pass = ParamTransformPass(
                seed: options.seed,
                seedLabel: options.seedText,
                inPlace: options.inPlace,
                phase: options.paramPhase
            )
            let report = try pass.run(paths: paths)
            print(report.summaryText())
        case "param-templates":
            print(KoParamUseTemplateLoader.previewCatalog())
        case "closure-templates":
            print(KoClosureExtraTemplateRepository.previewText())
        case "regroup":
            let options = RegroupOptions(args: Array(args.dropFirst()))
            let paths = resolvePaths(from: options.paths.isEmpty ? [] : ArraySlice(options.paths))
            if options.regroupPhase == .full {
                fputs(
                    "KoAst warning: regroup phase=full (legacy one-shot with syntheticParams/implWrapper). "
                        + "For stepwise debugging use --phase restructure, then wrap (future).\n",
                    stderr
                )
            } else if options.regroupPhase == .restructure {
                fputs(
                    "KoAst regroup phase=restructure: layer1+layer2 method move only (wrap=direct). "
                        + "Next: ko-ast transform func-wrapper (or --phase wrap).\n",
                    stderr
                )
            } else if options.regroupPhase == .wrap {
                fputs(
                    "KoAst regroup phase=wrap: alias of `transform func-wrapper`.\n",
                    stderr
                )
            }
            let outputDir: URL? = options.outputDir.map { URL(fileURLWithPath: $0) }
            let projectPath: URL? = options.projectPath.map { URL(fileURLWithPath: $0) }
            let pass = RegroupPass(
                seed: options.seed,
                seedLabel: options.seedText,
                inPlace: options.inPlace,
                phase: options.regroupPhase,
                layerCount: options.layerCount,
                classCountRange: options.classCountRange,
                layer2ClassCountRange: options.layer2ClassCountRange,
                outputDirectory: outputDir,
                projectPath: projectPath
            )
            let report = try pass.run(paths: paths)
            print(report.summaryText())
        case "func-wrapper", "funcWrapper", "regroup-new", "regroup-wrap":
            let options = TransformOptions(args: Array(args.dropFirst()))
            let paths = resolvePaths(from: options.paths.isEmpty ? [] : ArraySlice(options.paths))
            if subcommand == "regroup-wrap" {
                fputs("KoAst warning: `regroup-wrap` renamed to `func-wrapper`.\n", stderr)
            } else if subcommand == "regroup-new" {
                fputs("KoAst warning: `regroup-new` renamed to `func-wrapper`.\n", stderr)
            }
            let outputDir: URL? = options.outputDir.map { URL(fileURLWithPath: $0) }
            let pass = KoRegroupWrapPass(
                seed: options.seed,
                seedLabel: options.seedText,
                inPlace: options.inPlace,
                outputDirectory: outputDir
            )
            let report = try pass.run(paths: paths)
            print(report.summaryText())
        case "instance-static", "instanceStatic":
            let options = TransformOptions(args: Array(args.dropFirst()))
            let paths = resolvePaths(from: options.paths.isEmpty ? [] : ArraySlice(options.paths))
            let outputDir: URL? = options.outputDir.map { URL(fileURLWithPath: $0) }
            let pass = KoRegroupInstanceStaticPass(
                seed: options.seed,
                seedLabel: options.seedText,
                inPlace: options.inPlace,
                outputDirectory: outputDir
            )
            let report = try pass.run(paths: paths)
            print(report.summaryText())
        case "sync-calls":
            let options = TransformOptions(args: Array(args.dropFirst()))
            let paths = resolvePaths(from: options.paths.isEmpty ? [] : ArraySlice(options.paths))
            let pass = KoCallSiteSyncPass(inPlace: options.inPlace, seed: options.seed)
            let modified = try pass.run(paths: paths)
            print("KoAst sync-calls: modified_files=\(modified)")
        case "validate":
            let paths = resolvePaths(from: ArraySlice(args.dropFirst()))
            let issues = try KoTransformValidatePass().run(paths: paths)
            if issues.isEmpty {
                print("KoAst validate: ok (0 violations)")
                return
            }
            for issue in issues.prefix(30) {
                print(issue.description)
            }
            if issues.count > 30 {
                print("... and \(issues.count - 30) more")
            }
            throw KoTransformValidateError.violations(issues)
        case "split":
            let options = TransformOptions(args: Array(args.dropFirst()))
            let paths = resolvePaths(from: options.paths.isEmpty ? [] : ArraySlice(options.paths))
            let pass = SplitPass(seed: options.seed, seedLabel: options.seedText, inPlace: options.inPlace)
            let report = try pass.run(paths: paths)
            print(report.summaryText())
        case "void-merge", "voidMerge":
            let options = TransformOptions(args: Array(args.dropFirst()))
            let paths = resolvePaths(from: options.paths.isEmpty ? [] : ArraySlice(options.paths))
            let pass = VoidMergeTransformPass(
                seed: options.seed,
                seedLabel: options.seedText,
                inPlace: options.inPlace
            )
            let report = try pass.run(paths: paths)
            print(report.summaryText())
        case "call-chain", "callChain":
            let options = TransformOptions(args: Array(args.dropFirst()))
            let paths = resolvePaths(from: options.paths.isEmpty ? [] : ArraySlice(options.paths))
            let pass = CallChainTransformPass(
                seed: options.seed,
                seedLabel: options.seedText,
                inPlace: options.inPlace
            )
            let report = try pass.run(paths: paths)
            print(report.summaryText())
        case "control-flow", "controlFlow":
            let options = TransformOptions(args: Array(args.dropFirst()))
            let paths = resolvePaths(from: options.paths.isEmpty ? [] : ArraySlice(options.paths))
            let pass = ControlFlowTransformPass(
                seed: options.seed,
                seedLabel: options.seedText,
                inPlace: options.inPlace
            )
            let report = try pass.run(paths: paths)
            print(report.summaryText())
        case "return-wrap", "returnWrap":
            let options = TransformOptions(args: Array(args.dropFirst()))
            let paths = resolvePaths(from: options.paths.isEmpty ? [] : ArraySlice(options.paths))
            let pass = ReturnWrapTransformPass(
                seed: options.seed,
                seedLabel: options.seedText,
                inPlace: options.inPlace
            )
            let report = try pass.run(paths: paths)
            print(report.summaryText())
        case "fix-spacing", "fix-string-quotes", "format":
            let paths = resolvePaths(from: ArraySlice(args.dropFirst()))
            if subcommand == "fix-spacing" {
                let result = try FixOptionalSpacingPass().run(paths: paths)
                print("KoAst fix-spacing: modified_files=\(result.modifiedFiles) written_files=\(result.writtenFiles)")
            } else if subcommand == "fix-string-quotes" {
                let result = try FixStringQuotesPass().run(paths: paths)
                print(
                    "KoAst fix-string-quotes: modified_files=\(result.modifiedFiles) "
                        + "written_files=\(result.writtenFiles)"
                )
            } else {
                let result = try FormatSourcesPass().run(paths: paths)
                print("KoAst format: modified_files=\(result.modifiedFiles) total_files=\(result.totalFiles)")
            }
        default:
            printUsage()
        }
    }

    private func resolvePaths(from args: ArraySlice<String>) -> [URL] {
        let filtered = args.filter { !$0.hasPrefix("--") && !filteredPathToken($0) }
        if filtered.isEmpty {
            return KoSourceFile.defaultSourceURLs()
        }
        return filtered.map { URL(fileURLWithPath: ($0 as NSString).expandingTildeInPath) }
    }

    private func filteredPathToken(_ arg: String) -> Bool {
        arg == "--dry-run" || arg == "--seed" || arg == "--phase"
            || arg.hasPrefix("--classes-min") || arg.hasPrefix("--classes-max")
            || arg == "--output-dir" || arg == "--project-path"
    }

    private func printUsage() {
        print("""
        ko-ast — Swift syntax tree tooling for Runner

        Usage:
          ko-ast analyze [paths...]
          ko-ast transform params [--seed VALUE] [--phase wrap|rename|augment|shuffle|full] [--dry-run] [paths...]
          ko-ast transform param-templates
          ko-ast transform closure-templates
          ko-ast transform regroup [--seed VALUE] [--phase restructure|wrap|full] [--dry-run] [--output-dir DIR] [--project-path FILE] [--layers N] [--classes-min N] [--classes-max N] [--layer2-min N] [--layer2-max N] [paths...]
          ko-ast transform func-wrapper [--seed VALUE] [--dry-run] [--output-dir DIR] [paths...]
          ko-ast transform instance-static [--seed VALUE] [--dry-run] [--output-dir DIR] [paths...]
          ko-ast transform sync-calls [--dry-run] [paths...]
          ko-ast transform validate [paths...]
          ko-ast transform split [--seed VALUE] [--dry-run] [paths...]
          ko-ast transform call-chain [--seed VALUE] [--dry-run] [paths...]
          ko-ast transform void-merge [--seed VALUE] [--dry-run] [paths...]
          ko-ast transform control-flow [--seed VALUE] [--dry-run] [paths...]
          ko-ast transform return-wrap [--seed VALUE] [--dry-run] [paths...]
          ko-ast transform fix-spacing [paths...]
          ko-ast transform fix-string-quotes [paths...]
          ko-ast transform format [paths...]
          ko-ast help

        Seed (omit --seed for a different result each run):
          (default) random, e.g. random-A3F21B9C — replay with the same --seed from the report
          KO_AST_SEED=42          same as --seed 42 (env, no flag)
          --seed random           same as default
          --seed time             minute bucket, e.g. 2026-05-29-18-53 (stable within the same minute)
          --seed 42
          --seed 2026-05-29-18-53

        Config:
          Resources/ko_ast_config.json — transform params / regroup / split 运行参数

        Pipeline (recommended):
          split → params → regroup(restructure) → func-wrapper → instance-static → control-flow — see ios/scripts/ko-ast-transform-all.py
          split → call-chain → void-merge → return-wrap → params → regroup(restructure) → func-wrapper → instance-static → control-flow — recommended

        Examples:
          swift run ko-ast analyze
          swift run ko-ast transform params
          swift run ko-ast transform regroup --phase restructure --seed 0
          swift run ko-ast transform func-wrapper --seed 0
          swift run ko-ast transform regroup --dry-run
          swift run ko-ast transform regroup
          swift run ko-ast transform validate
          swift run ko-ast transform split --dry-run
          swift run ko-ast transform split --seed random-A3F21B9C
        """)
    }
}

private struct TransformOptions {
    let seed: UInt64
    let seedText: String
    let inPlace: Bool
    let paramPhase: KoParamTransformPhase
    let outputDir: String?
    let projectPath: String?
    let paths: [String]

    init(args: [String]) {
        var seedText: String?
        var inPlace = true
        var phaseRaw: String?
        var outputDir: String?
        var projectPath: String?
        var paths: [String] = []
        var index = 0
        while index < args.count {
            let arg = args[index]
            if arg == "--seed", index + 1 < args.count {
                seedText = args[index + 1]
                index += 2
                continue
            }
            if arg.hasPrefix("--phase=") {
                phaseRaw = String(arg.dropFirst("--phase=".count))
                index += 1
                continue
            }
            if arg == "--phase", index + 1 < args.count {
                phaseRaw = args[index + 1]
                index += 2
                continue
            }
            if arg == "--output-dir", index + 1 < args.count {
                outputDir = args[index + 1]
                index += 2
                continue
            }
            if arg == "--project-path", index + 1 < args.count {
                projectPath = args[index + 1]
                index += 2
                continue
            }
            if arg == "--dry-run" {
                inPlace = false
                index += 1
                continue
            }
            if !arg.hasPrefix("--") {
                paths.append(arg)
            }
            index += 1
        }
        let resolved = KoSeedParser.resolve(seedText)
        self.seedText = resolved.label
        self.seed = resolved.value
        self.inPlace = inPlace
        self.outputDir = outputDir
        self.projectPath = projectPath
        if let phaseRaw, KoParamTransformPhase(cliValue: phaseRaw) == nil {
            fputs("KoAst error: unknown --phase '\(phaseRaw)' (use wrap|rename|augment|shuffle|full)\n", stderr)
            exit(1)
        }
        self.paramPhase = KoParamTransformPhase(cliValue: phaseRaw) ?? .full
        self.paths = paths
    }
}

private struct RegroupOptions {
    let seed: UInt64
    let seedText: String
    let inPlace: Bool
    let regroupPhase: KoRegroupTransformPhase
    let layerCount: Int
    let classCountRange: ClosedRange<Int>
    let layer2ClassCountRange: ClosedRange<Int>
    let outputDir: String?
    let projectPath: String?
    let paths: [String]

    init(args: [String]) {
        var seedText: String?
        var inPlace = true
        var phaseRaw: String?
        var outputDir: String?
        var projectPath: String?
        var paths: [String] = []
        var minClasses = 8
        var maxClasses = 30
        var layerCount = 2
        var layer2Min = 2
        var layer2Max = 8
        var index = 0
        while index < args.count {
            let arg = args[index]
            if arg == "--seed", index + 1 < args.count {
                seedText = args[index + 1]
                index += 2
                continue
            }
            if arg == "--phase", index + 1 < args.count {
                phaseRaw = args[index + 1]
                index += 2
                continue
            }
            if arg == "--output-dir", index + 1 < args.count {
                outputDir = args[index + 1]
                index += 2
                continue
            }
            if arg == "--project-path", index + 1 < args.count {
                projectPath = args[index + 1]
                index += 2
                continue
            }
            if arg == "--dry-run" {
                inPlace = false
                index += 1
                continue
            }
            if arg == "--layers", index + 1 < args.count, let value = Int(args[index + 1]) {
                layerCount = value
                index += 2
                continue
            }
            if arg == "--classes-min", index + 1 < args.count, let value = Int(args[index + 1]) {
                minClasses = value
                index += 2
                continue
            }
            if arg == "--classes-max", index + 1 < args.count, let value = Int(args[index + 1]) {
                maxClasses = value
                index += 2
                continue
            }
            if arg == "--layer2-min", index + 1 < args.count, let value = Int(args[index + 1]) {
                layer2Min = value
                index += 2
                continue
            }
            if arg == "--layer2-max", index + 1 < args.count, let value = Int(args[index + 1]) {
                layer2Max = value
                index += 2
                continue
            }
            if !arg.hasPrefix("--") {
                paths.append(arg)
            }
            index += 1
        }
        if let phaseRaw, KoRegroupTransformPhase(cliValue: phaseRaw) == nil {
            fputs("KoAst error: unknown --phase '\(phaseRaw)' (use restructure|wrap|full)\n", stderr)
            exit(1)
        }
        let resolved = KoSeedParser.resolve(seedText)
        self.seedText = resolved.label
        self.seed = resolved.value
        self.inPlace = inPlace
        self.regroupPhase = KoRegroupTransformPhase(cliValue: phaseRaw) ?? .full
        self.layerCount = layerCount
        self.classCountRange = min(minClasses, maxClasses)...max(minClasses, maxClasses)
        self.layer2ClassCountRange = min(layer2Min, layer2Max)...max(layer2Min, layer2Max)
        self.outputDir = outputDir
        self.projectPath = projectPath
        self.paths = paths
    }
}
