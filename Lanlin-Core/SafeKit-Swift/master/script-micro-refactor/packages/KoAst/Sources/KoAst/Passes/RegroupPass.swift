import Foundation
import SwiftParser
import SwiftSyntax

struct RegroupPass {
    let seed: UInt64
    let seedLabel: String
    let inPlace: Bool
    let phase: KoRegroupTransformPhase
    let layerCount: Int
    let classCountRange: ClosedRange<Int>
    let layer2ClassCountRange: ClosedRange<Int>
    let outputDirectory: URL
    let projectPath: URL

    init(
        seed: UInt64,
        seedLabel: String,
        inPlace: Bool = true,
        phase: KoRegroupTransformPhase = .full,
        layerCount: Int = 2,
        classCountRange: ClosedRange<Int> = 8...30,
        layer2ClassCountRange: ClosedRange<Int> = 2...8,
        outputDirectory: URL? = nil,
        projectPath: URL? = nil
    ) {
        self.seed = seed
        self.seedLabel = seedLabel
        self.inPlace = inPlace
        self.phase = phase
        self.layerCount = max(1, layerCount)
        self.classCountRange = classCountRange
        self.layer2ClassCountRange = layer2ClassCountRange
        self.outputDirectory = outputDirectory ?? KoRegroupPaths.coreOutputDirectory()
        self.projectPath = projectPath ?? KoRegroupPaths.projectFile()
    }

    func run(paths: [URL]) throws -> KoRegroupReport {
        KoRegroupProfiler.reset()
        if phase == .wrap {
            return try runWrapPhase(paths: paths)
        }
        let sourcePaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        var files = try KoSourceFile.collectSwiftFiles(at: sourcePaths)
        let kernelTypeAliases = KoRegroupKernelTypeAliasSupport.collect(from: files)

        var allPlans: [KoRegroupPlan] = []
        var totalGenerated = 0
        var totalModified = 0
        var totalMoved = 0
        var totalDelegates = 0
        var kernelHolderMap: [String: String] = [:]
        var kernelInitParamMap: [String: String] = [:]
        var cumulativeRouting: [String: KoRegroupMethodRoute] = [:]
        var mergedObjcRouting: [String: KoRegroupObjcRoute] = [:]

        if inPlace {
            try FileManager.default.createDirectory(at: outputDirectory, withIntermediateDirectories: true)
        }

        var cumulativeContainerPatches: [KoRegroupContainerPatch] = []
        var cumulativeHostFacadePatches: [KoRegroupHostFacadePatch] = []
        var cumulativeDelegateClasses: [KoRegroupDelegateClassPlan] = []
        var cumulativeAnchorMethods = Set<String>()
        var delegatePlacements: [String: String] = [:]
        var templateUsage = KoParamUseTemplateUsage(
            maxPerTemplate: KoAstConfig.shared.transformRegroup.paramUse.maxPerTemplateGroup
        )
        let wrapPolicy = phase.wrapPolicy

        for layer in 1...layerCount {
            let layerSeed = derivedSeed(base: seed, layer: layer)
            let plan: KoRegroupPlan

            if layer == 1 {
                let extracted = extractMethods(from: files, layer: 1)
                KoRegroupProfiler.lap("extract-L1")
                let planner = KoRegroupPlanner(
                    seed: layerSeed,
                    seedLabel: seedLabel,
                    layer: 1,
                    classCountRange: classCountRange,
                    wrapPolicy: wrapPolicy
                )
                plan = planner.build(
                    methods: extracted.koMethods,
                    delegateMethods: extracted.delegateMethods,
                    templateUsage: &templateUsage
                )
                for cls in plan.classes where cls.form == .instance {
                    guard let holder = cls.koKernelHolderName else { continue }
                    kernelHolderMap[cls.className] = holder
                    kernelInitParamMap[cls.className] = cls.initParamName
                }
                mergedObjcRouting.merge(plan.objcMethodRouting) { _, new in new }
                totalDelegates = plan.delegateClasses.count
                KoRegroupProfiler.lap("plan-L1")
            } else {
                files = try reloadCoreFiles(sourcePaths: sourcePaths)
                let grouped = extractLayer2Grouped(from: files)
                let hostContexts = readHostContexts(
                    from: files,
                    kernelHolderMap: kernelHolderMap,
                    kernelInitParamMap: kernelInitParamMap
                )
                plan = KoRegroupPlanner.buildLayer2(
                    groupedMethods: grouped,
                    hostContexts: hostContexts,
                    seed: layerSeed,
                    seedLabel: seedLabel,
                    classCountRange: layer2ClassCountRange,
                    existingClassNames: existingRegroupClassNames(from: files),
                    templateUsage: &templateUsage,
                    wrapPolicy: wrapPolicy
                )
                KoRegroupProfiler.lap("plan-L2")
            }

            allPlans.append(plan)
            try KoRegroupInitSafetyValidator.validate(patches: plan.containerPatches)
            cumulativeContainerPatches = mergeContainerPatches(cumulativeContainerPatches, plan.containerPatches)
            cumulativeHostFacadePatches = mergeHostFacadePatches(cumulativeHostFacadePatches, plan.hostFacadePatches)
            cumulativeRouting.merge(plan.methodRouting) { existing, incoming in
                KoRegroupRoutingMerge.prefer(existing: existing, incoming: incoming)
            }
            cumulativeAnchorMethods.formUnion(plan.anchorMethods)
            for delegate in plan.delegateClasses {
                if !cumulativeDelegateClasses.contains(where: { $0.className == delegate.className }) {
                    cumulativeDelegateClasses.append(delegate)
                }
            }
            totalMoved += plan.methodRouting.count

            if inPlace && (!plan.classes.isEmpty || !plan.delegateClasses.isEmpty) {
                KoRegroupProfiler.lap("pre-apply-L\(layer)")
                let result = try apply(
                    plan: plan,
                    cumulativeRouting: cumulativeRouting,
                    cumulativeContainerPatches: cumulativeContainerPatches,
                    cumulativeHostFacadePatches: cumulativeHostFacadePatches,
                    cumulativeDelegateClasses: cumulativeDelegateClasses,
                    cumulativeAnchorMethods: cumulativeAnchorMethods,
                    files: files,
                    objcRouting: mergedObjcRouting,
                    layer: layer
                )
                totalGenerated += result.generatedFiles
                totalModified += result.modifiedFiles
                delegatePlacements.merge(result.delegatePlacements) { _, new in new }
                KoRegroupProfiler.lap("apply-L\(layer)")
                files = try reloadCoreFiles(sourcePaths: sourcePaths)
                KoRegroupProfiler.lap("reload-L\(layer)")
            }
        }

        KoRegroupProfiler.lap("layers")

        let classCount = allPlans.reduce(0) { $0 + $1.classCount }

        var formattedFiles = 0
        var postPatchResults: [KoRegroupPostPatchResult] = []
        if inPlace {
            let protocolHolderClasses = allPlans.flatMap(\.classes).filter { $0.holderProtocolName != nil }
            try finalizeProtocolHolders(plans: allPlans)
            KoRegroupProfiler.lap("finalize-protocol")
            try applyFacadeForwardRepairs(in: outputDirectory)
            KoRegroupProfiler.lap("facade-repair")
            _ = try KoRegroupKernelPropertyQualifier.qualify(directory: outputDirectory)
            KoRegroupProfiler.lap("qualify-kernel-props")
            try finalizeCoreFiles(
                directory: outputDirectory,
                routing: cumulativeRouting,
                delegateClasses: cumulativeDelegateClasses,
                objcRouting: mergedObjcRouting,
                hostFacadePatches: cumulativeHostFacadePatches,
                containerPatches: cumulativeContainerPatches,
                protocolHolderClasses: protocolHolderClasses,
                allClasses: allPlans.flatMap(\.classes)
            )
            KoRegroupProfiler.lap("finalize-core")
            if !kernelTypeAliases.isEmpty {
                try KoRegroupKernelTypeAliasSupport.apply(
                    directory: outputDirectory,
                    entries: kernelTypeAliases
                )
                KoRegroupProfiler.lap("kernel-typealias")
            }
            try finalizeExternalCallers(
                sourcePaths: sourcePaths,
                routing: cumulativeRouting,
                delegateClasses: cumulativeDelegateClasses,
                objcRouting: mergedObjcRouting
            )
            KoRegroupProfiler.lap("finalize-external")
            postPatchResults = try KoRegroupPostPatchRunner.run(
                context: KoRegroupPostPatchContext(
                    directory: outputDirectory,
                    projectPath: projectPath,
                    seed: seed,
                    seedLabel: seedLabel
                )
            )
            KoRegroupProfiler.lap("post-patches")
            _ = try KoRegroupEmptyFileCleaner.clean(directory: outputDirectory, projectPath: projectPath)
            KoRegroupProfiler.lap("empty-file-clean")
            let resyncCatalog = KoCallSitePlanCatalog.build(fromDirectory: outputDirectory, seed: seed)
            _ = try KoRegroupRoutingCallArgumentSync.syncDirectory(
                outputDirectory,
                catalog: resyncCatalog
            )
            KoRegroupProfiler.lap("call-site-resync")
            try applyPostResyncSelfRepairs(
                directory: outputDirectory,
                delegateClasses: cumulativeDelegateClasses,
                objcRouting: mergedObjcRouting
            )
            KoRegroupProfiler.lap("post-resync-self-repair")
            _ = try KoRegroupPBXWriter.pruneMissingKoRFiles(in: outputDirectory, projectPath: projectPath)
            KoRegroupProfiler.lap("pbx-prune")
            _ = try KoRegroupPBXWriter.syncCoreSwiftFilesToRunnerTarget(
                in: outputDirectory,
                projectPath: projectPath,
                seed: seed
            )
            KoRegroupProfiler.lap("pbx-sync-runner")
            try KoRegroupInitSafetyValidator.validate(directory: outputDirectory)
            KoRegroupProfiler.lap("init-safety")
            formattedFiles = try KoSwiftSourceFormatter.formatRegroupSwiftFiles(in: outputDirectory)
            KoRegroupProfiler.lap("format")
            let finalPlan = KoRegroupPlan(
                seedLabel: seedLabel,
                seedValue: seed,
                layer: layerCount,
                classCount: classCount,
                classes: allPlans.flatMap(\.classes),
                methodRouting: cumulativeRouting,
                objcMethodRouting: mergedObjcRouting,
                delegateClasses: cumulativeDelegateClasses,
                anchorMethods: cumulativeAnchorMethods,
                containerPatches: cumulativeContainerPatches,
                hostFacadePatches: cumulativeHostFacadePatches
            )
            try applyFormattingRepairs(in: outputDirectory, regroupPlan: finalPlan)
            KoRegroupProfiler.lap("format-repair")
            try shuffleKernelInit(in: outputDirectory)
            KoRegroupProfiler.lap("shuffle-init")
            try finalizeProtocolDelegateAssignments(
                delegateClasses: cumulativeDelegateClasses,
                routing: cumulativeRouting,
                objcRouting: mergedObjcRouting
            )
            KoRegroupProfiler.lap("delegate-protocol-assignments")
        }

        KoRegroupProfiler.report()
        return KoRegroupReport(
            seedLabel: seedLabel,
            seedValue: seed,
            phase: phase,
            dryRun: !inPlace,
            layerCount: layerCount,
            classCount: classCount,
            movedMethods: totalMoved,
            generatedFiles: totalGenerated + postPatchResults.reduce(0) { $0 + $1.createdFiles.count },
            modifiedFiles: totalModified + postPatchResults.reduce(0) { $0 + $1.modifiedFiles.count },
            formattedFiles: formattedFiles,
            delegateProtocolsMoved: totalDelegates,
            postPatchResults: postPatchResults,
            delegatePlacements: delegatePlacements,
            plans: allPlans
        )
    }

    private func runWrapPhase(paths: [URL]) throws -> KoRegroupReport {
        let wrapPass = KoRegroupWrapPass(
            seed: seed,
            seedLabel: seedLabel,
            inPlace: inPlace,
            outputDirectory: outputDirectory
        )
        let wrapReport = try wrapPass.run(paths: paths)
        return KoRegroupReport(
            seedLabel: seedLabel,
            seedValue: seed,
            phase: phase,
            dryRun: wrapReport.dryRun,
            layerCount: 0,
            classCount: 0,
            movedMethods: 0,
            generatedFiles: 0,
            modifiedFiles: wrapReport.modifiedFiles + wrapReport.callSitesUpdated,
            formattedFiles: wrapReport.formattedFiles,
            delegateProtocolsMoved: 0,
            postPatchResults: [],
            delegatePlacements: [:],
            plans: []
        )
    }

    /// call-site-resync 之后再次修正 observer / static `(KoKernel) ->` 的 `self` 引用。
    private func applyPostResyncSelfRepairs(
        directory: URL,
        delegateClasses: [KoRegroupDelegateClassPlan],
        objcRouting: [String: KoRegroupObjcRoute]
    ) throws {
        let kernelURL = directory.appendingPathComponent("KoKernel.swift")
        let kernelSource = (try? String(contentsOf: kernelURL, encoding: .utf8)) ?? ""
        let catalog = KoRegroupRoutingCatalog.build(
            regroupRouting: [:],
            kernelSource: kernelSource
        )
        let regroupPlan = KoRegroupPlan(
            seedLabel: seedLabel,
            seedValue: seed,
            layer: 0,
            classCount: 0,
            classes: [],
            methodRouting: catalog,
            objcMethodRouting: objcRouting,
            delegateClasses: delegateClasses,
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let urls = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "swift" }
        for url in urls {
            var source = try String(contentsOf: url, encoding: .utf8)
            let original = source
            source = KoRegroupBodyRewriter.rewriteObserverSelfReferences(source, regroupPlan: regroupPlan)
            source = KoRegroupBodyRewriter.rewriteStaticKernelSelfInClosures(source)
            guard source != original else { continue }
            try source.write(to: url, atomically: true, encoding: .utf8)
        }
    }

    private func finalizeCoreFiles(
        directory: URL,
        routing: [String: KoRegroupMethodRoute],
        delegateClasses: [KoRegroupDelegateClassPlan],
        objcRouting: [String: KoRegroupObjcRoute],
        hostFacadePatches: [KoRegroupHostFacadePatch] = [],
        containerPatches: [KoRegroupContainerPatch] = [],
        protocolHolderClasses: [KoRegroupClassPlan] = [],
        allClasses: [KoRegroupClassPlan] = [],
        resyncDelegates: Bool = true
    ) throws {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        )
        .filter { $0.pathExtension == "swift" }

        let kernelURL = directory.appendingPathComponent("KoKernel.swift")
        let kernelSource = (try? String(contentsOf: kernelURL, encoding: .utf8)) ?? ""
        let catalog = KoRegroupRoutingCatalog.build(
            regroupRouting: routing,
            kernelSource: kernelSource
        )

        let regroupPlan = KoRegroupPlan(
            seedLabel: seedLabel,
            seedValue: seed,
            layer: 0,
            classCount: 0,
            classes: [],
            methodRouting: catalog,
            objcMethodRouting: objcRouting,
            delegateClasses: delegateClasses,
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )

        if resyncDelegates {
            _ = try KoRegroupRoutingCallSync.resyncDelegateClasses(
                in: directory,
                delegateClasses: delegateClasses,
                regroupPlan: regroupPlan
            )
        }

        let callSiteCatalog = KoCallSitePlanCatalog.build(fromDirectory: directory, seed: seed)
        let kernelHolderByClass = KoRegroupProtocolHolder.kernelHolderMap(from: containerPatches)
        var hostSourcesByClassName: [String: String] = [:]
        for patch in hostFacadePatches {
            let hostURL = directory.appendingPathComponent(patch.fileName)
            guard FileManager.default.fileExists(atPath: hostURL.path) else { continue }
            var hostSource = try String(contentsOf: hostURL, encoding: .utf8)
            let patched = KoRegroupHostFacadePatcher.patch(source: hostSource, patch: patch)
            if patched != hostSource {
                try patched.write(to: hostURL, atomically: true, encoding: .utf8)
                hostSource = patched
            }
            hostSourcesByClassName[patch.hostClassName] = hostSource
        }

        for url in urls {
            var source = try String(contentsOf: url, encoding: .utf8)
            let original = source

            if let cls = protocolHolderClasses.first(where: { $0.fileName == url.lastPathComponent }) {
                let facadePatch = hostFacadePatches.first { $0.hostClassName == cls.className }
                let containerPatch = containerPatches.first { $0.containerClassName == cls.className }
                source = KoRegroupProtocolHolder.syncProtocolBlock(
                    source: source,
                    plan: cls,
                    allClasses: allClasses,
                    hostFacadePatch: facadePatch,
                    containerPatch: containerPatch
                )
            }

            source = KoRegroupProtocolHolderCallSync.sync(
                source: source,
                fileName: url.lastPathComponent,
                protocolHolderClasses: protocolHolderClasses
            )

            source = KoRegroupProtocolHolder.syncHolderChainCalls(
                source: source,
                hostFacadePatches: hostFacadePatches,
                kernelHolderByClass: kernelHolderByClass,
                protocolTypedKernelHolders: KoRegroupProtocolHolder.protocolTypedKernelHolders(
                    from: containerPatches
                ),
                hostSourcesByClassName: hostSourcesByClassName
            )

            source = KoRegroupRoutingCallSync.sync(
                source: source,
                fileName: url.lastPathComponent,
                routing: catalog
            )

            source = KoRegroupRoutingCallArgumentSync.sync(
                source: source,
                fileName: url.lastPathComponent,
                catalog: callSiteCatalog
            )

            source = KoRegroupKernelPatcher.ensureBootstrapInLoginRoot(source: source, routing: catalog)
            if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
                source = KoRegroupDelegateAccess.syncInSource(
                    source,
                    fileName: url.lastPathComponent,
                    plan: regroupPlan,
                    callSiteCatalog: callSiteCatalog
                )
            } else {
                source = KoRegroupBodyRewriter.rewriteDelegateSelfAssignments(source, regroupPlan: regroupPlan)
            }
            source = KoRegroupBodyRewriter.rewriteObserverSelfReferences(source, regroupPlan: regroupPlan)
            source = KoRegroupBodyRewriter.rewriteStaticKernelSelfInClosures(source)
            source = KoRegroupImportSync.sync(source: source)
            guard source != original else { continue }
            try source.write(to: url, atomically: true, encoding: .utf8)
        }
    }

    /// regroup 最后一步：format / shuffle 之后统一修正所有协议对象赋值（`navigationDelegate = vc` 等）。
    private func finalizeProtocolDelegateAssignments(
        delegateClasses: [KoRegroupDelegateClassPlan],
        routing: [String: KoRegroupMethodRoute],
        objcRouting: [String: KoRegroupObjcRoute]
    ) throws {
        let regroupPlan = KoRegroupDelegateAccess.regroupPlanForDelegateSync(
            seedLabel: seedLabel,
            seedValue: seed,
            routing: routing,
            objcRouting: objcRouting,
            delegateClasses: delegateClasses,
            directory: outputDirectory
        )
        guard !regroupPlan.delegateClasses.isEmpty else { return }
        let callSiteCatalog = KoCallSitePlanCatalog.build(fromDirectory: outputDirectory, seed: seed)
        if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            _ = try KoRegroupDelegateAccess.syncDirectory(
                outputDirectory,
                plan: regroupPlan,
                callSiteCatalog: callSiteCatalog
            )
            return
        }
        let urls = try FileManager.default.contentsOfDirectory(at: outputDirectory, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "swift" }
        for url in urls {
            var source = try String(contentsOf: url, encoding: .utf8)
            let original = source
            source = KoRegroupBodyRewriter.rewriteObserverSelfReferences(source, regroupPlan: regroupPlan)
            source = KoRegroupBodyRewriter.rewriteDelegateSelfAssignments(source, regroupPlan: regroupPlan)
            guard source != original else { continue }
            try source.write(to: url, atomically: true, encoding: .utf8)
        }
    }

    /// Regroup 输入含 Core 外壳文件时，同步 `KoKernel.ko_shared.ko_*` 调用路径（按 loginRoot 调用点发现，不限 AppDelegate）。
    private func finalizeExternalCallers(
        sourcePaths: [URL],
        routing: [String: KoRegroupMethodRoute],
        delegateClasses: [KoRegroupDelegateClassPlan],
        objcRouting: [String: KoRegroupObjcRoute]
    ) throws {
        let outputPath = outputDirectory.standardizedFileURL.path
        let externalURLs = externalCallerURLs(sourcePaths: sourcePaths, outputPath: outputPath)
        guard !externalURLs.isEmpty else { return }

        let kernelURL = outputDirectory.appendingPathComponent("KoKernel.swift")
        let kernelSource = (try? String(contentsOf: kernelURL, encoding: .utf8)) ?? ""
        let catalog = KoRegroupRoutingCatalog.build(
            regroupRouting: routing,
            kernelSource: kernelSource
        )
        let regroupPlan = KoRegroupPlan(
            seedLabel: seedLabel,
            seedValue: seed,
            layer: 0,
            classCount: 0,
            classes: [],
            methodRouting: catalog,
            objcMethodRouting: objcRouting,
            delegateClasses: delegateClasses,
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
        let callSiteCatalog = KoCallSitePlanCatalog.build(fromDirectory: outputDirectory, seed: seed)

        for url in externalURLs {
            var source = try String(contentsOf: url, encoding: .utf8)
            let original = source
            source = KoRegroupRoutingCallSync.sync(
                source: source,
                fileName: url.lastPathComponent,
                routing: catalog
            )
            source = KoRegroupRoutingCallArgumentSync.sync(
                source: source,
                fileName: url.lastPathComponent,
                catalog: callSiteCatalog
            )
            if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
                source = KoRegroupDelegateAccess.syncInSource(
                    source,
                    fileName: url.lastPathComponent,
                    plan: regroupPlan,
                    callSiteCatalog: callSiteCatalog
                )
            }
            guard source != original else { continue }
            try source.write(to: url, atomically: true, encoding: .utf8)
        }
    }

    private func externalCallerURLs(sourcePaths: [URL], outputPath: String) -> [URL] {
        var candidates = sourcePaths.filter { url in
            var isDir: ObjCBool = false
            guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir) else { return false }
            return !isDir.boolValue && url.pathExtension == "swift"
        }
        // Core 外 loginRoot 调用点（不依赖 AppDelegate 路径）
        candidates.append(contentsOf: KoProjectPaths.discoverExternalLoginRootCallerURLs())
        for url in KoSourceFile.defaultSourceURLs() {
            var isDir: ObjCBool = false
            guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir),
                  !isDir.boolValue,
                  url.pathExtension == "swift"
            else { continue }
            candidates.append(url)
        }
        var seen = Set<String>()
        return candidates.filter { url in
            let path = url.standardizedFileURL.path
            guard !path.hasPrefix(outputPath) else { return false }
            return seen.insert(path).inserted
        }
    }

    private func finalizeProtocolHolders(plans: [KoRegroupPlan]) throws {
        try KoRegroupProtocolHolder.finalize(in: outputDirectory, plans: plans)
    }

    private func applyFacadeForwardRepairs(in directory: URL) throws {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter { $0.pathExtension == "swift" }
        for url in urls {
            var source = try String(contentsOf: url, encoding: .utf8)
            let repaired = KoRegroupFacadeForwardFixer.repair(source)
            guard repaired != source else { continue }
            try repaired.write(to: url, atomically: true, encoding: .utf8)
        }
    }

    private func shuffleKernelInit(in directory: URL) throws {
        let url = directory.appendingPathComponent("KoKernel.swift")
        guard FileManager.default.fileExists(atPath: url.path) else { return }
        let source = try String(contentsOf: url, encoding: .utf8)
        let shuffled = KoRegroupKernelPatcher.shuffleKernelInitBody(source: source, seed: seed)
        guard shuffled != source else { return }
        try shuffled.write(to: url, atomically: true, encoding: .utf8)
    }

    private func applyFormattingRepairs(in directory: URL, regroupPlan: KoRegroupPlan? = nil) throws {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        )
        .filter { $0.pathExtension == "swift" }

        for url in urls {
            let original = try String(contentsOf: url, encoding: .utf8)
            var source = KoRegroupFormattingFixer.repair(original, regroupPlan: regroupPlan)
            source = KoRegroupImportSync.sync(source: source)
            guard source != original else { continue }
            try source.write(to: url, atomically: true, encoding: .utf8)
        }
    }

    private struct LayerApplyResult {
        let generatedFiles: Int
        let modifiedFiles: Int
        let delegatePlacements: [String: String]
    }

    private struct ExtractedMethods {
        let koMethods: [KoRegroupExtractedMethod]
        let delegateMethods: [KoRegroupExtractedMethod]
    }

    private func apply(
        plan: KoRegroupPlan,
        cumulativeRouting: [String: KoRegroupMethodRoute],
        cumulativeContainerPatches: [KoRegroupContainerPatch],
        cumulativeHostFacadePatches: [KoRegroupHostFacadePatch],
        cumulativeDelegateClasses: [KoRegroupDelegateClassPlan],
        cumulativeAnchorMethods: Set<String>,
        files: [KoSourceFile],
        objcRouting: [String: KoRegroupObjcRoute],
        layer: Int
    ) throws -> LayerApplyResult {
        var generatedFiles = 0
        var modifiedFiles = 0
        let movedNames = KoRegroupMethodPairing.expandNames(Set(plan.methodRouting.keys))
            .subtracting(cumulativeAnchorMethods)
        let movedProtocols = Set(plan.delegateClasses.flatMap(\.protocols))
        let skipRewriteFiles: Set<String> = layer == 1
            ? Set(plan.classes.map(\.fileName) + plan.delegateClasses.map(\.fileName))
            : []

        let effectivePlan = KoRegroupPlan(
            seedLabel: plan.seedLabel,
            seedValue: plan.seedValue,
            layer: plan.layer,
            classCount: plan.classCount,
            classes: plan.classes,
            methodRouting: cumulativeRouting,
            objcMethodRouting: objcRouting,
            delegateClasses: cumulativeDelegateClasses,
            anchorMethods: cumulativeAnchorMethods,
            containerPatches: cumulativeContainerPatches,
            hostFacadePatches: cumulativeHostFacadePatches
        )
        let delegateByProtocol = KoRegroupDelegateAccess.map(plan: effectivePlan)

        let carrierIndex = try KoRegroupReturnWrapCarrierSync.buildCarrierIndex(directory: outputDirectory)
        var globalPlacedCarriers = Set<String>()

        for cls in plan.classes {
            if layer == 2 {
                continue
            }
            var content = KoRegroupGenerator.generateClassFile(plan: cls, regroupPlan: effectivePlan)
            content = KoRegroupKernelPatcher.normalizeKernelInit(source: content)
            content = KoRegroupFormattingFixer.repair(content, regroupPlan: effectivePlan)
            content = KoRegroupBareAnchorQualifier.qualify(content, routing: effectivePlan.methodRouting)
            content = KoRegroupObjcSelectorRewriter.rewrite(content, plan: effectivePlan)
            let beforeCarriers = content
            content = KoRegroupReturnWrapCarrierSync.appendCarriers(
                to: content,
                names: KoRegroupReturnWrapCarrierSync.carrierNames(in: cls),
                index: carrierIndex,
                alreadyPlacedGlobally: globalPlacedCarriers
            )
            globalPlacedCarriers.formUnion(
                KoRegroupReturnWrapCarrierSync.newlyAppendedCarrierNames(before: beforeCarriers, after: content)
            )
            let url = outputDirectory.appendingPathComponent(cls.fileName)
            try content.write(to: url, atomically: true, encoding: .utf8)
            generatedFiles += 1
        }
        KoRegroupProfiler.lap("apply-L\(layer)-gen-classes")

        var placementRNG = KoSeededRNG(seed: derivedSeed(base: seed, layer: 991))
        let hostFiles = KoRegroupFilePlacement.eligibleHostFiles(in: outputDirectory)
        guard !hostFiles.isEmpty || plan.delegateClasses.isEmpty else {
            throw KoRegroupFilePlacementError.noHostFiles
        }
        var delegatePlacements: [String: String] = [:]

        var callSiteCatalog = KoCallSitePlanCatalog.build(fromDirectory: outputDirectory, seed: seed)
        let returnIndex = KoRegroupDelegateReturnForward.buildIndex(fromDirectory: outputDirectory)
        for delegate in plan.delegateClasses {
            guard let host = KoRegroupFilePlacement.pickHost(from: hostFiles, rng: &placementRNG) else {
                throw KoRegroupFilePlacementError.noHostFiles
            }
            let block = KoRegroupGenerator.generateDelegateClassBlock(
                plan: delegate,
                regroupPlan: effectivePlan,
                callSiteCatalog: callSiteCatalog,
                returnIndex: returnIndex
            )
            let repairedBlock = KoRegroupFormattingFixer.repair(
                KoRegroupKernelPatcher.normalizeKernelInit(source: block),
                regroupPlan: effectivePlan
            )
            let hostURL = outputDirectory.appendingPathComponent(host)
            try KoRegroupFilePlacement.appendToFile(
                at: hostURL,
                imports: delegate.imports,
                body: repairedBlock
            )
            delegatePlacements[delegate.className] = host
            modifiedFiles += 1
            callSiteCatalog = KoCallSitePlanCatalog.build(fromDirectory: outputDirectory, seed: seed)
        }
        KoRegroupProfiler.lap("apply-L\(layer)-delegates")

        let newFileNames: [String]
        if layer == 1 {
            newFileNames = plan.classes.map(\.fileName)
            try KoRegroupPBXWriter.addFiles(newFileNames, projectPath: projectPath, seed: seed)
        } else {
            newFileNames = []
        }

        let objcPlan = effectivePlan
        var layer2AppendedFiles = Set<String>()

        for file in files where !skipRewriteFiles.contains(file.url.lastPathComponent) {
            var tree = KoSyntaxParser.parse(file: file)

            let callRewriter = KoRegroupCallRewriter(sourceFile: file, routing: cumulativeRouting)
            tree = callRewriter.visit(tree)

            if !delegateByProtocol.isEmpty {
                let delegateRewriter = KoRegroupDelegateAssignRewriter(
                    sourceFile: file,
                    delegateByProtocol: delegateByProtocol,
                    methodRouting: cumulativeRouting,
                    callSiteCatalog: callSiteCatalog
                )
                tree = delegateRewriter.visit(tree)
            }

            if shouldRemoveMethods(from: file, movedNames: movedNames, movedProtocols: movedProtocols, layer: layer) {
                let removal = KoRegroupRemovalRewriter(
                    sourceFile: file,
                    movedMethodNames: movedNames,
                    movedProtocolKeys: movedProtocols
                )
                tree = removal.visit(tree)
            }

            if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite,
               !objcPlan.objcMethodRouting.isEmpty
            {
                let objcRewriter = KoRegroupObjcTargetRewriter(
                    sourceFile: file,
                    objcRouting: objcPlan.objcMethodRouting
                )
                tree = objcRewriter.visit(tree)
            }

            var output = KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite
                ? KoRegroupSyntaxEmitter.emitSourceFile(tree)
                : tree.description
            if !KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
                output = KoRegroupFormattingFixer.repair(output, regroupPlan: effectivePlan)
            }
            if !file.relativePath.hasSuffix("KoDelegates.swift"),
               !KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite
            {
                output = KoRegroupCallSiteRewriter.rewrite(output, routing: cumulativeRouting)
            }
            if !KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
                output = KoRegroupFormattingFixer.repair(output, regroupPlan: effectivePlan)
            }
            if layer == 2, !KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
                output = KoRegroupBodyRewriter.rewriteDelegateSelfAssignments(output, regroupPlan: effectivePlan)
            }
            if !file.relativePath.hasSuffix("KoKernel.swift"),
               !KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite
            {
                output = KoRegroupBareAnchorQualifier.qualify(output, routing: cumulativeRouting)
            }
            if !KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
                output = KoRegroupObjcSelectorRewriter.rewrite(output, plan: objcPlan)
            }

            for patch in effectivePlan.containerPatches where patch.fileName == file.url.lastPathComponent {
                output = KoRegroupContainerPatcher.patch(source: output, patch: patch, plan: effectivePlan)
            }

            if file.relativePath.hasSuffix("KoKernel.swift") {
                output = KoRegroupContainerPatcher.patchAll(source: output, plan: effectivePlan, containerName: "KoKernel")
                output = KoRegroupKernelPatcher.normalizeKernelInit(source: output)
            }

            if output != file.text {
                try output.write(to: file.url, atomically: true, encoding: .utf8)
                modifiedFiles += 1
            }
        }
        KoRegroupProfiler.lap("apply-L\(layer)-rewrite-files")

        if layer == 2 {
            let byFile = Dictionary(grouping: plan.classes, by: \.fileName)
            for (fileName, classes) in byFile.sorted(by: { $0.key < $1.key }) {
                let url = outputDirectory.appendingPathComponent(fileName)
                guard FileManager.default.fileExists(atPath: url.path) else { continue }
                var existing = try String(contentsOf: url, encoding: .utf8)
                if let facadePatch = cumulativeHostFacadePatches.first(where: { $0.fileName == fileName }) {
                    existing = KoRegroupHostFacadePatcher.patch(source: existing, patch: facadePatch)
                }
                existing = KoRegroupFileMerger.mergeImports(into: existing, imports: classes.flatMap(\.imports))
                let existingTypes = KoRegroupClassNameExtractor.extract(from: existing)
                var layer2Blocks: [String] = []
                for cls in classes.sorted(by: { $0.className < $1.className }) {
                    if existingTypes.contains(cls.className) { continue }
                    var block = KoRegroupGenerator.generateClassBlock(
                        plan: cls,
                        regroupPlan: effectivePlan,
                        callSiteCatalog: callSiteCatalog
                    )
                    block = KoRegroupKernelPatcher.normalizeKernelInit(source: block)
                    if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
                        block = KoRegroupObjcSyntaxRewriter.rewrite(
                            source: block,
                            plan: effectivePlan,
                            owningClassName: cls.className,
                            sameClassMethodNames: Set(cls.methods.map(\.method.name))
                        )
                    } else {
                        block = KoRegroupFormattingFixer.repair(block, regroupPlan: effectivePlan)
                        block = KoRegroupBareAnchorQualifier.qualify(block, routing: effectivePlan.methodRouting)
                        block = KoRegroupObjcSelectorRewriter.rewrite(block, plan: effectivePlan)
                    }
                    layer2Blocks.append(block)
                }
                let hostName = classes.first?.hostContainer?.className
                    ?? KoRegroupTypeKind.primaryKoRType(in: existing)?.name
                    ?? (fileName as NSString).deletingPathExtension
                existing = KoRegroupFilePlacement.appendLayer2Blocks(
                    to: existing,
                    hostTypeName: hostName,
                    blocks: layer2Blocks
                )
                let beforeCarriers = existing
                existing = KoRegroupReturnWrapCarrierSync.appendCarriers(
                    to: existing,
                    names: KoRegroupReturnWrapCarrierSync.carrierNames(in: classes),
                    index: carrierIndex,
                    alreadyPlacedGlobally: globalPlacedCarriers
                )
                globalPlacedCarriers.formUnion(
                    KoRegroupReturnWrapCarrierSync.newlyAppendedCarrierNames(
                        before: beforeCarriers,
                        after: existing
                    )
                )
                if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
                    existing = KoRegroupDelegateAccess.syncInSource(
                        existing,
                        fileName: fileName,
                        plan: effectivePlan,
                        callSiteCatalog: callSiteCatalog
                    )
                } else {
                    existing = KoRegroupCallSiteRewriter.rewrite(existing, routing: cumulativeRouting)
                    existing = KoRegroupFormattingFixer.repair(existing, regroupPlan: effectivePlan)
                    existing = KoRegroupBodyRewriter.rewriteDelegateSelfAssignments(existing, regroupPlan: effectivePlan)
                    existing = KoRegroupBareAnchorQualifier.qualify(existing, routing: cumulativeRouting)
                }
                try existing.write(to: url, atomically: true, encoding: .utf8)
                layer2AppendedFiles.insert(fileName)
                modifiedFiles += 1
            }
            let orphans = try KoRegroupOrphanCleaner.cleanLayer2Orphans(
                directory: outputDirectory,
                projectPath: projectPath
            )
            if !orphans.isEmpty {
                modifiedFiles += orphans.count
            }
            KoRegroupProfiler.lap("apply-L\(layer)-layer2-append")
        }

        _ = try KoRegroupReturnWrapCarrierSync.pruneOrphanCarriers(in: outputDirectory)
        try KoRegroupReturnWrapCarrierSync.pruneDuplicateCrossFileCarriers(in: outputDirectory)
        return LayerApplyResult(
            generatedFiles: generatedFiles,
            modifiedFiles: modifiedFiles,
            delegatePlacements: delegatePlacements
        )
    }

    private func extractMethods(from files: [KoSourceFile], layer: Int) -> ExtractedMethods {
        var koMethods: [KoRegroupExtractedMethod] = []
        var delegateMethods: [KoRegroupExtractedMethod] = []

        for file in files {
            let tree = KoSyntaxParser.parse(file: file)
            let extracted = KoRegroupMethodExtractor(file: file.relativePath).extract(tree: tree)
            for method in extracted {
                if method.isProtocolRequirement {
                    if file.relativePath.hasSuffix("KoDelegates.swift") {
                        delegateMethods.append(method)
                    }
                    continue
                }
                guard method.name.hasPrefix("ko_") else { continue }
                if layer == 1 {
                    if file.relativePath.hasSuffix("KoDelegateLogic.swift") {
                        koMethods.append(method)
                    } else if method.extendedType == "KoKernel" {
                        koMethods.append(method)
                    }
                }
            }
        }
        return ExtractedMethods(koMethods: koMethods, delegateMethods: delegateMethods)
    }

    private func extractLayer2Grouped(from files: [KoSourceFile]) -> [String: [KoRegroupExtractedMethod]] {
        var grouped: [String: [KoRegroupExtractedMethod]] = [:]
        for file in files where isRegroupClassFile(file) && !isDelegateRegroupFile(file) {
            let tree = KoSyntaxParser.parse(file: file)
            let extracted = KoRegroupMethodExtractor(file: file.relativePath).extract(tree: tree)
            let parentName = file.url.deletingPathExtension().lastPathComponent
            var byName: [String: KoRegroupExtractedMethod] = [:]
            for method in extracted where shouldRegroupLayer2(method) {
                let hostType = method.extendedType ?? parentName
                guard hostType == parentName else { continue }
                if let existing = byName[method.name] {
                    if existing.bodyText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                       !method.bodyText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                    {
                        byName[method.name] = method
                    }
                } else {
                    byName[method.name] = method
                }
            }
            if !byName.isEmpty {
                grouped[parentName] = Array(byName.values)
            }
        }
        return grouped
    }

    private func shouldRegroupLayer2(_ method: KoRegroupExtractedMethod) -> Bool {
        guard method.name.hasPrefix("ko_") else { return false }
        if method.hasObjcAttribute || method.name.hasPrefix("ko_objc_") { return false }
        if method.isOverride { return false }
        if method.isProtocolRequirement { return false }
        if method.extendedType == nil { return false }
        return true
    }

    private func readHostContexts(
        from files: [KoSourceFile],
        kernelHolderMap: [String: String],
        kernelInitParamMap: [String: String]
    ) -> [String: KoRegroupHostContext] {
        var contexts: [String: KoRegroupHostContext] = [:]
        for file in files where isRegroupClassFile(file) && !isDelegateRegroupFile(file) {
            guard let text = try? String(contentsOf: file.url, encoding: .utf8),
                  let context = KoRegroupHostContextReader.read(
                    from: text,
                    fileName: file.url.lastPathComponent,
                    kernelHolderMap: kernelHolderMap,
                    kernelInitParamMap: kernelInitParamMap
                  ) else { continue }
            contexts[context.className] = context.enriched(kernelInitParamMap: kernelInitParamMap)
        }
        return contexts
    }

    private func reloadCoreFiles(sourcePaths: [URL]) throws -> [KoSourceFile] {
        try KoSourceFile.collectSwiftFiles(at: sourcePaths)
    }

    private func derivedSeed(base: UInt64, layer: Int) -> UInt64 {
        base &+ UInt64(layer) &* 0x9E3779B97F4A7C15
    }

    private func isRegroupClassFile(_ file: KoSourceFile) -> Bool {
        let name = file.url.lastPathComponent
        return name.hasPrefix("KoR") && name.hasSuffix(".swift")
    }

    private func isDelegateRegroupFile(_ file: KoSourceFile) -> Bool {
        file.url.lastPathComponent.contains("_900")
    }

    private func mergeContainerPatches(
        _ existing: [KoRegroupContainerPatch],
        _ incoming: [KoRegroupContainerPatch]
    ) -> [KoRegroupContainerPatch] {
        var grouped = Dictionary(uniqueKeysWithValues: existing.map { ($0.containerClassName, $0) })
        for patch in incoming {
            if var current = grouped[patch.containerClassName] {
                for assignment in patch.holderAssignments {
                    if !current.holderAssignments.contains(where: { $0.holder == assignment.holder }) {
                        current.holderAssignments.append(assignment)
                    }
                }
                grouped[patch.containerClassName] = current
            } else {
                grouped[patch.containerClassName] = patch
            }
        }
        return Array(grouped.values)
    }

    private func mergeHostFacadePatches(
        _ existing: [KoRegroupHostFacadePatch],
        _ incoming: [KoRegroupHostFacadePatch]
    ) -> [KoRegroupHostFacadePatch] {
        var grouped = Dictionary(uniqueKeysWithValues: existing.map { ($0.hostClassName, $0) })
        for patch in incoming {
            if var current = grouped[patch.hostClassName] {
                for method in patch.methods {
                    if let idx = current.methods.firstIndex(where: { $0.signature == method.signature }) {
                        let existing = current.methods[idx]
                        if method.callArgs.filter({ $0 == "," }).count
                            > existing.callArgs.filter({ $0 == "," }).count
                        {
                            current.methods[idx] = method
                        }
                    } else {
                        current.methods.append(method)
                    }
                }
                grouped[patch.hostClassName] = current
            } else {
                grouped[patch.hostClassName] = patch
            }
        }
        return Array(grouped.values)
    }

    private func existingRegroupClassNames(from files: [KoSourceFile]) -> Set<String> {
        var names = Set<String>()
        for file in files where isRegroupClassFile(file) || isDelegateRegroupFile(file) {
            names.formUnion(KoRegroupClassNameExtractor.extract(from: file.text))
        }
        return names
    }

    private func shouldRemoveMethods(
        from file: KoSourceFile,
        movedNames: Set<String>,
        movedProtocols: Set<String>,
        layer: Int
    ) -> Bool {
        guard !movedNames.isEmpty else { return false }
        if file.relativePath.hasSuffix("KoDelegateLogic.swift") { return true }
        if file.relativePath.hasSuffix("KoDelegates.swift") { return layer == 1 && !movedProtocols.isEmpty }
        if file.relativePath.hasSuffix("KoKernel.swift") { return layer == 1 }
        if file.relativePath.hasSuffix("KoClasses.swift") { return false }
        if isRegroupClassFile(file) { return layer == 2 }
        return file.relativePath.contains("/Core/Ko")
    }
}

enum RegroupPassError: Error, CustomStringConvertible {
    case wrapPhaseNotImplemented
    case missingRestructureOutput

    var description: String {
        switch self {
        case .wrapPhaseNotImplemented:
            return "regroup phase=wrap is not implemented yet; use phase=restructure first, then params augment"
        case .missingRestructureOutput:
            return "regroup phase=wrap requires restructure output (KoR*.swift); run phase=restructure or restore backup first"
        }
    }
}

enum KoRegroupEmptyFileCleaner {
    static func shouldDelete(relativePath: String, text: String) -> Bool {
        guard relativePath.contains("/Core/Ko") else { return false }
        let name = (relativePath as NSString).lastPathComponent
        if name == "KoKernel.swift" || name == "KoClasses.swift" { return false }
        if name.hasPrefix("KoR") { return false }
        return !text.contains("func ")
    }

    static func clean(directory: URL, projectPath: URL) throws -> [String] {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter { $0.pathExtension == "swift" }

        var deleted: [String] = []
        for url in urls {
            let text = try String(contentsOf: url, encoding: .utf8)
            let relative = KoProjectPaths.relativePath(fromProjectRoot: url)
            guard shouldDelete(relativePath: relative, text: text) else { continue }
            try FileManager.default.removeItem(at: url)
            deleted.append(url.lastPathComponent)
        }
        if !deleted.isEmpty {
            try KoRegroupPBXWriter.removeFiles(deleted, projectPath: projectPath)
        }
        return deleted
    }
}

enum KoRegroupPaths {
    static func packageRoot() -> URL {
        KoProjectPaths.packageRoot()
    }

    static func iosRoot() -> URL {
        KoProjectPaths.projectRoot()
    }

    static func coreOutputDirectory() -> URL {
        KoProjectPaths.coreOutputDirectory()
    }

    static func projectFile() -> URL {
        KoProjectPaths.projectFile()
    }
}
