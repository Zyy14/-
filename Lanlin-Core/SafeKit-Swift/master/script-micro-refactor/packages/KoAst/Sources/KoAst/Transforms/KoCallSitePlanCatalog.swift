import Foundation
import SwiftSyntax

/// 同一 `ko_*` 名可能有多份声明（static / 多类型）；调用点按匹配度选最合适的一份。
struct KoCallSitePlanCatalog {
    let byName: [String: [KoParamTransformPlan]]
    /// 规划期扫描：`file|function` → `tuple.member` → 初始化表达式源码。
    let tupleMemberForwardIndex: [String: [String: String]]

    static let empty = KoCallSitePlanCatalog(byName: [:], tupleMemberForwardIndex: [:])

    init(
        byName: [String: [KoParamTransformPlan]],
        tupleMemberForwardIndex: [String: [String: String]] = [:]
    ) {
        self.byName = byName
        self.tupleMemberForwardIndex = tupleMemberForwardIndex
    }

    func plan(for call: FunctionCallExprSyntax, methodName: String) -> KoParamTransformPlan? {
        guard let variants = byName[methodName], !variants.isEmpty else { return nil }
        if variants.count == 1 { return variants[0] }
        return KoCallSitePlanCatalog.pickBest(variants: variants, call: call)
    }

    /// 与当前函数声明匹配的计划（用于 params 改签名，避免 static / instance 混用）。
    func planForDeclaration(name: String, isStatic: Bool, regularParamCount: Int) -> KoParamTransformPlan? {
        guard let variants = byName[name] else { return nil }
        let sameStatic = variants.filter { $0.isStatic == isStatic }
        let pool = sameStatic.isEmpty ? variants : sameStatic
        if let exact = pool.first(where: { $0.params.filter { !$0.isClosure }.count == regularParamCount }) {
            return exact
        }
        return pool.min(by: { $0.params.count < $1.params.count })
    }

    /// `KoX.ko_foo` 未写 `()` 时，仅当目录中存在零个常规形参的 `ko_foo` 声明才补括号。
    func planForImplicitCall(_ node: MemberAccessExprSyntax, methodName: String) -> KoParamTransformPlan? {
        guard let variants = byName[methodName], !variants.isEmpty else { return nil }
        let zeroArg = variants.filter { Self.regularCount($0) == 0 }
        guard !zeroArg.isEmpty else { return nil }
        let callIsStatic = KoParamCallMatcher.isStaticCall(ExprSyntax(node))
        let pool = zeroArg.filter { $0.isStatic == callIsStatic }
        return (pool.isEmpty ? zeroArg : pool).first
    }

    /// 供 regroup delegate 等生成代码时使用（无 call 节点则取 static 优先的最窄可调用签名）。
    func planForGeneratedCall(methodName: String, preferStatic: Bool) -> KoParamTransformPlan? {
        guard let variants = byName[methodName], !variants.isEmpty else { return nil }
        let filtered = variants.filter { plan in
            plan.isStatic == preferStatic
        }
        let pool = filtered.isEmpty ? variants : filtered
        return pool.min(by: { Self.regularCount($0) < Self.regularCount($1) }) ?? pool[0]
    }

    /// 从目录内 Swift 源码构建调用点目录（regroup 生成 delegate 时使用）。
    /// 传入与 params 相同的 `seed` 时，catalog 保留 shuffle/rename 前的 `originalParams`。
    static func build(fromDirectory directory: URL, seed: UInt64? = nil) -> KoCallSitePlanCatalog {
        let key = directory.standardizedFileURL.path + (seed.map { "|seed:\($0)" } ?? "")
        let snapshot = directorySnapshot(directory)
        if let cached = buildCache[key], cached.snapshot == snapshot {
            return cached.catalog
        }
        let catalog = buildUncached(fromDirectory: directory, seed: seed)
        buildCache[key] = CachedBuild(snapshot: snapshot, catalog: catalog)
        return catalog
    }

    /// 目录内容变更后丢弃缓存（一般由 mtime 快照自动失效；显式调用用于测试）。
    static func invalidateBuildCache(for directory: URL? = nil) {
        if let directory {
            buildCache.removeValue(forKey: directory.standardizedFileURL.path)
        } else {
            buildCache.removeAll()
        }
    }

    private struct CachedBuild {
        let snapshot: DirectorySnapshot
        let catalog: KoCallSitePlanCatalog
    }

    private struct DirectorySnapshot: Equatable {
        let files: [String: FileFingerprint]
    }

    private struct FileFingerprint: Equatable {
        let size: UInt64
        let mtime: TimeInterval
    }

    private static var buildCache: [String: CachedBuild] = [:]

    private static func buildUncached(fromDirectory directory: URL, seed: UInt64? = nil) -> KoCallSitePlanCatalog {
        guard let urls = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter({ $0.pathExtension == "swift" }) else {
            return .empty
        }
        var methods: [KoCollectedMethod] = []
        let collector = KoParamMethodCollector()
        for url in urls {
            let text = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            let file = KoSourceFile(url: url, relativePath: url.lastPathComponent, text: text)
            let tree = KoSyntaxParser.parse(file: file)
            methods.append(
                contentsOf: collector.collect(
                    tree: tree,
                    file: file.relativePath,
                    excludedNames: KoCallSiteSyncExclusions.methodNames
                )
            )
        }
        let augmentPlans = augmentPlansForCatalog(methods: methods, seed: seed)
        let tupleIndex = KoTupleMemberForwardTable.buildIndex(fromDirectory: directory)
        let catalog = KoMethodSignatureIndex.buildCatalog(from: methods, augmentPlans: augmentPlans)
        return KoCallSitePlanCatalog(
            byName: catalog.byName,
            tupleMemberForwardIndex: tupleIndex
        )
    }

    private static func augmentPlansForCatalog(methods: [KoCollectedMethod], seed: UInt64?) -> [KoParamTransformPlan] {
        guard let seed else { return [] }
        let buildResult = KoParamTransformPlanner(seed: seed).buildPlans(from: methods)
        return Array(buildResult.plans.values)
    }

    private static func directorySnapshot(_ directory: URL) -> DirectorySnapshot {
        guard let urls = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: [.fileSizeKey, .contentModificationDateKey]
        ).filter({ $0.pathExtension == "swift" }) else {
            return DirectorySnapshot(files: [:])
        }
        var files: [String: FileFingerprint] = [:]
        files.reserveCapacity(urls.count)
        for url in urls {
            let values = try? url.resourceValues(forKeys: [.fileSizeKey, .contentModificationDateKey])
            let size = UInt64(values?.fileSize ?? 0)
            let mtime = values?.contentModificationDate?.timeIntervalSince1970 ?? 0
            files[url.lastPathComponent] = FileFingerprint(size: size, mtime: mtime)
        }
        return DirectorySnapshot(files: files)
    }

    private static func regularCount(_ plan: KoParamTransformPlan) -> Int {
        plan.params.callSiteRegularParams.count
    }

    private static func pickBest(
        variants: [KoParamTransformPlan],
        call: FunctionCallExprSyntax
    ) -> KoParamTransformPlan {
        let callSlots = call.arguments.count + (call.trailingClosure != nil ? 1 : 0)
        // 实参不足时优先选形参最多的声明（避免 `ko_dict(host)` 误匹配到窄签名而跳过补参）。
        if callSlots > 0,
           let maxRegular = variants.map({ regularCount($0) }).max(),
           maxRegular > callSlots
        {
            let callIsStatic = KoParamCallMatcher.isStaticCall(call.calledExpression)
            let pool = variants.filter { $0.isStatic == callIsStatic }
            let candidates = pool.isEmpty ? variants : pool
            if let widest = candidates.max(by: { regularCount($0) < regularCount($1) }),
               regularCount(widest) > callSlots
            {
                return widest
            }
        }
        if call.trailingClosure != nil,
           let closurePlan = variants.first(where: { $0.params.contains(where: \.isClosure) })
        {
            return closurePlan
        }
        let hasCompletionLabel = call.arguments.contains { $0.label?.text == "completion" }
        let closureVariants = variants.filter { $0.params.contains(where: \.isClosure) }
        if hasCompletionLabel,
           let widest = closureVariants.max(by: { regularCount($0) < regularCount($1) }),
           callSlots < regularCount(widest)
        {
            return widest
        }
        if callUsesLegacyExternalLabel(call, variants: variants),
           let widest = variants.max(by: { Self.regularCount($0) < Self.regularCount($1) })
        {
            return widest
        }
        if callHasForeignLabels(call, variants: variants),
           let widest = variants.max(by: { Self.regularCount($0) < Self.regularCount($1) })
        {
            return widest
        }
        let callIsStatic = KoParamCallMatcher.isStaticCall(call.calledExpression)
        let pool = variants.filter { plan in
            if callIsStatic { return plan.isStatic }
            return !plan.isStatic
        }
        let candidates = pool.isEmpty ? variants : pool
        if let widest = candidates
            .filter({ Self.regularCount($0) >= callSlots })
            .max(by: { Self.regularCount($0) < Self.regularCount($1) }),
           Self.regularCount(widest) > callSlots
        {
            return widest
        }

        var best = variants[0]
        var bestScore = Int.min

        for plan in variants {
            let bindings = KoParamCallMatcher.bindings(
                from: call,
                declarationParams: plan.params,
                trailingClosure: call.trailingClosure
            )
            let regular = plan.params.filter { !$0.isClosure }
            let matched = regular.filter { bindings[$0.name] != nil }.count
            var score = matched * 100 - max(0, regular.count - matched) * 10
            for argument in call.arguments {
                guard let label = argument.label?.text, label != "_" else { continue }
                if plan.params.contains(where: { KoParamCallArgumentBuilder.matchesCallLabel(label, param: $0) }) {
                    score += 5
                }
            }
            if plan.isStatic == callIsStatic { score += 50 }
            if score > bestScore {
                bestScore = score
                best = plan
            } else if score == bestScore, regular.count > Self.regularCount(best) {
                best = plan
            }
        }

        if let widest = candidates
            .filter({ Self.regularCount($0) >= callSlots })
            .max(by: { Self.regularCount($0) < Self.regularCount($1) })
        {
            return widest
        }
        if callSlots == 0,
           let widest = candidates.max(by: { Self.regularCount($0) < Self.regularCount($1) }),
           Self.regularCount(widest) > 0
        {
            return widest
        }
        return best
    }

    /// 调用 label 仍是增参前的内部名（如 `isAuto:` / `key:`），与当前声明的外部 label 不一致。
    private static func callHasForeignLabels(
        _ call: FunctionCallExprSyntax,
        variants: [KoParamTransformPlan]
    ) -> Bool {
        for argument in call.arguments {
            guard let label = argument.label?.text, label != "_" else { continue }
            if variants.contains(where: { plan in
                !plan.params.contains(where: { KoParamCallArgumentBuilder.matchesCallLabel(label, param: $0) })
            }) {
                return true
            }
        }
        return false
    }

    private static func callUsesLegacyExternalLabel(
        _ call: FunctionCallExprSyntax,
        variants: [KoParamTransformPlan]
    ) -> Bool {
        for argument in call.arguments {
            guard let label = argument.label?.text, label != "_" else { continue }
            if variants.contains(where: { plan in
                plan.params.contains { $0.name == label && $0.label != label && $0.label != "_" }
            }) {
                return true
            }
        }
        return false
    }
}
