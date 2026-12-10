import Foundation
import SwiftSyntax

/// regroup / params 之后，按源码里**当前**的 `ko_*` 方法签名，把所有调用点参数补齐。
struct KoCallSiteSyncPass {
    let inPlace: Bool
    let seed: UInt64?

    init(inPlace: Bool = true, seed: UInt64? = nil) {
        self.inPlace = inPlace
        self.seed = seed
    }

    /// - Parameter catalog: 非 nil 时仅同步目录内方法（params 单步应传入当次 planner 产物，避免全量重绑）。
    func run(paths: [URL], catalog: KoCallSitePlanCatalog? = nil) throws -> Int {
        let sourcePaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        let writeFiles = try KoSourceFile.collectSwiftFiles(at: sourcePaths)
        let resolvedCatalog: KoCallSitePlanCatalog
        if let catalog {
            resolvedCatalog = catalog
        } else {
            let indexRoots = indexRootsForCatalog(writeFiles: writeFiles, requestedPaths: sourcePaths)
            let indexFiles = try KoSourceFile.collectSwiftFiles(at: indexRoots)
            let methods = collectMethods(from: indexFiles)
            let augmentPlans = augmentPlansForCatalog(methods: methods)
            resolvedCatalog = KoMethodSignatureIndex.buildCatalog(from: methods, augmentPlans: augmentPlans)
        }
        let catalog = resolvedCatalog

        var modifiedFiles = 0
        var allFailures: [KoArgumentMapper.Failure] = []
        for file in writeFiles {
            let synced = syncFile(catalog: catalog, file: file)
            allFailures.append(contentsOf: synced.failures)
            guard synced.changed else { continue }
            modifiedFiles += 1
            if inPlace {
                try synced.text.write(to: file.url, atomically: true, encoding: .utf8)
            }
        }
        if KoAstConfig.shared.callSiteV2.failOnUnmappedCall, !allFailures.isEmpty {
            let preview = allFailures.prefix(8).map { "\($0.methodName).\($0.paramName): \($0.reason)" }.joined(separator: "; ")
            fputs("KoAst sync-calls: unmapped=\(allFailures.count) (\(preview))\n", stderr)
            throw KoCallSiteSyncError.unmappedArguments(allFailures)
        }
        return modifiedFiles
    }

    private struct SyncedFile {
        let text: String
        let failures: [KoArgumentMapper.Failure]
        let changed: Bool
    }

    private func syncFile(catalog: KoCallSitePlanCatalog, file: KoSourceFile) -> SyncedFile {
        var text = file.text
        var failures: [KoArgumentMapper.Failure] = []
        let iterations = KoAstConfig.shared.callSiteV2.useSyntaxCallSync ? 4 : 6
        for _ in 0..<iterations {
            if KoAstConfig.shared.callSiteV2.useSyntaxCallSync {
                let pass = KoCallSiteSyntaxSyncApplier.apply(catalog: catalog, to: text, file: file)
                failures = pass.failures
                text = pass.text
            } else {
                text = KoCallSiteReplacementApplier.apply(catalog: catalog, to: text, file: file)
            }
            var next = KoSwiftSourceFormatter.collapseExcessiveBlankLines(text)
            if !next.contains("#selector(") {
                next = KoSwiftSourceFormatter.formatRunnerBaseline(next)
            }
            if next == text { break }
            text = next
        }
        return SyncedFile(text: text, failures: failures, changed: text != file.text)
    }

    /// 索引范围：全量 Runner；若只处理 Core 下单文件/目录则只索引同级 Core，避免漏声明且控制规模。
    private func indexRootsForCatalog(writeFiles: [KoSourceFile], requestedPaths: [URL]) -> [URL] {
        let defaultRoots = KoSourceFile.defaultSourceURLs()
        if requestedPaths.isEmpty { return defaultRoots }
        if writeFiles.count == 1, writeFiles[0].url.pathExtension == "swift" {
            return [writeFiles[0].url.deletingLastPathComponent()]
        }
        let coreRoot = KoRegroupPaths.coreOutputDirectory()
        let writeInCore = writeFiles.allSatisfy { $0.url.path.hasPrefix(coreRoot.path + "/") }
        if writeInCore { return [coreRoot] }
        return defaultRoots
    }

    private func augmentPlansForCatalog(methods: [KoCollectedMethod]) -> [KoParamTransformPlan] {
        guard let seed else { return [] }
        let buildResult = KoParamTransformPlanner(seed: seed).buildPlans(from: methods)
        return Array(buildResult.plans.values)
    }

    private func collectMethods(from files: [KoSourceFile]) -> [KoCollectedMethod] {
        var all: [KoCollectedMethod] = []
        let collector = KoParamMethodCollector()
        for file in files {
            if file.relativePath.hasSuffix("KoDelegates.swift") { continue }
            let tree = KoSyntaxParser.parse(file: file)
            all.append(
                contentsOf: collector.collect(
                    tree: tree,
                    file: file.relativePath,
                    excludedNames: KoCallSiteSyncExclusions.methodNames
                )
            )
        }
        return all
    }
}
