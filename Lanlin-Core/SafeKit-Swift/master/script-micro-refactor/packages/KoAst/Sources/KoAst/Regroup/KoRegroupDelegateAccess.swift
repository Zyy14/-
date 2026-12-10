import Foundation
import SwiftSyntax

enum KoRegroupDelegateAccess {
    static func map(plan: KoRegroupPlan) -> [String: String] {
        var result: [String: String] = [:]
        for delegate in plan.delegateClasses {
            let access = "KoKernel.ko_shared.\(delegate.koKernelHolderName)"
            for proto in delegate.protocols {
                result[proto] = access
            }
        }
        return result
    }

    static func target(forProtocol protocolName: String, plan: KoRegroupPlan) -> String? {
        for delegate in plan.delegateClasses where delegate.protocols.contains(protocolName) {
            return "KoKernel.ko_shared.\(delegate.koKernelHolderName)"
        }
        return nil
    }

    /// 合并 plan 内 delegate 与 Core 目录 layout（KoKernel holder 已落地），避免 map 缺项时误写 `KoKernel.ko_shared`。
    static func mergedDelegateClasses(
        planClasses: [KoRegroupDelegateClassPlan],
        directory: URL
    ) -> [KoRegroupDelegateClassPlan] {
        let kernelURL = directory.appendingPathComponent("KoKernel.swift")
        let kernelSource = (try? String(contentsOf: kernelURL, encoding: .utf8)) ?? ""
        let layout = KoRegroupExistingLayoutReader.read(directory: directory, kernelSource: kernelSource)
        var merged = planClasses
        for delegate in layout.delegateClasses {
            guard !merged.contains(where: { $0.className == delegate.className }) else { continue }
            merged.append(delegate)
        }
        return merged
    }

    static func regroupPlanForDelegateSync(
        seedLabel: String,
        seedValue: UInt64,
        routing: [String: KoRegroupMethodRoute],
        objcRouting: [String: KoRegroupObjcRoute],
        delegateClasses: [KoRegroupDelegateClassPlan],
        directory: URL
    ) -> KoRegroupPlan {
        KoRegroupPlan(
            seedLabel: seedLabel,
            seedValue: seedValue,
            layer: 0,
            classCount: 0,
            classes: [],
            methodRouting: routing,
            objcMethodRouting: objcRouting,
            delegateClasses: mergedDelegateClasses(planClasses: delegateClasses, directory: directory),
            anchorMethods: [],
            containerPatches: [],
            hostFacadePatches: []
        )
    }

    /// 文件级：将 `navigationDelegate = self` 等改为 `KoKernel.ko_shared.ko_*`（AST，与 L1 文件级 rewriter 同规则）。
    static func syncInSource(
        _ source: String,
        fileName: String,
        plan: KoRegroupPlan,
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) -> String {
        let delegateMap = map(plan: plan)
        guard !delegateMap.isEmpty else { return source }
        let trimmed = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return source }
        let file = KoSourceFile(
            url: URL(fileURLWithPath: fileName),
            relativePath: fileName,
            text: source
        )
        var tree = KoSyntaxParser.parse(file: file)
        tree = KoRegroupDelegateAssignRewriter(
            sourceFile: file,
            delegateByProtocol: delegateMap,
            methodRouting: plan.methodRouting,
            callSiteCatalog: callSiteCatalog
        ).visit(tree)
        return KoRegroupSyntaxEmitter.emitSourceFile(tree)
    }

    /// 目录内全部 `.swift` 文件跑一遍协议 delegate 赋值修正（regroup 收尾或 control-flow 后重同步）。
    static func syncDirectory(
        _ directory: URL,
        plan: KoRegroupPlan,
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) throws -> Int {
        guard !map(plan: plan).isEmpty else { return 0 }
        let urls = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "swift" }
        var modified = 0
        for url in urls {
            let source = try String(contentsOf: url, encoding: .utf8)
            let updated = syncInSource(
                source,
                fileName: url.lastPathComponent,
                plan: plan,
                callSiteCatalog: callSiteCatalog
            )
            guard updated != source else { continue }
            try updated.write(to: url, atomically: true, encoding: .utf8)
            modified += 1
        }
        return modified
    }

    /// control-flow 等后续 pass 可能把 `uiDelegate = self` 变成 `= vc`；按 Core 目录现有 layout 再跑一遍 delegate 赋值修正。
    static func syncCoreDirectory(_ directory: URL? = nil) throws -> Int {
        let dir = directory ?? KoProjectPaths.coreOutputDirectory()
        let plan = regroupPlanForDelegateSync(
            seedLabel: "delegate-resync",
            seedValue: 0,
            routing: [:],
            objcRouting: [:],
            delegateClasses: [],
            directory: dir
        )
        guard !map(plan: plan).isEmpty else { return 0 }
        return try syncDirectory(dir, plan: plan)
    }
}
