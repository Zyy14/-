import Foundation

enum KoRegroupTypeKind: String, CaseIterable {
    case `class`
    case `struct`
    case `enum`

    var declarationPrefix: String {
        switch self {
        case .class: return "final class"
        case .struct: return "struct"
        case .enum: return "enum"
        }
    }

    func openingLine(name: String, inherits: String = "") -> String {
        switch self {
        case .class: return "final class \(name)\(inherits) {"
        case .struct: return "struct \(name)\(inherits) {"
        case .enum: return "enum \(name)\(inherits) {"
        }
    }

    static func primaryKoRType(in source: String) -> (name: String, kind: KoRegroupTypeKind)? {
        guard let regex = try? NSRegularExpression(
            pattern: #"(?:final class|struct|enum)\s+(KoR[A-F0-9]+_\d+(?:_\d+)?)"#
        ) else { return nil }
        let range = NSRange(source.startIndex..., in: source)
        guard let match = regex.firstMatch(in: source, options: [], range: range),
              match.numberOfRanges > 1,
              let nameRange = Range(match.range(at: 1), in: source),
              let fullRange = Range(match.range, in: source) else { return nil }
        let name = String(source[nameRange])
        let head = String(source[fullRange])
        if head.hasPrefix("final class") { return (name, .class) }
        if head.hasPrefix("struct") { return (name, .struct) }
        return (name, .enum)
    }
}

enum KoRegroupClassForm: String, CaseIterable {
    case singleton
    case instance
    case staticMethods
}

enum KoRegroupWrapStyle: String {
    case direct
    case syntheticParams
    case implWrapper
    /// phase=wrap：`ko_xNew` 增参后调用原 `ko_x`，原方法不改。
    case newWrapper
}

enum KoRegroupParamLimits {
    /// Max parameters on a public wrapper signature (original + synthetic, including trailing closures).
    static let maxPublicParamCount = 4
}

enum KoRegroupMethodPairing {
    static func implCompanionName(for methodName: String) -> String? {
        if methodName.hasSuffix("Impl") {
            let base = String(methodName.dropLast(4))
            return base.isEmpty || !base.hasPrefix("ko_") ? nil : base
        }
        return methodName + "Impl"
    }

    static func expandNames(_ names: Set<String>) -> Set<String> {
        var result = names
        for name in names {
            if let companion = implCompanionName(for: name) {
                result.insert(companion)
            }
        }
        return result
    }

    static func groupedUnits(from methods: [KoRegroupExtractedMethod]) -> [[KoRegroupExtractedMethod]] {
        let byName = Dictionary(grouping: methods, by: \.name).mapValues { $0[0] }
        var used = Set<String>()
        var units: [[KoRegroupExtractedMethod]] = []
        for method in methods {
            guard !used.contains(method.name) else { continue }
            var unit = [method]
            used.insert(method.name)
            if let companion = implCompanionName(for: method.name),
               let pair = byName[companion], !used.contains(companion)
            {
                unit.append(pair)
                used.insert(companion)
            }
            units.append(unit)
        }
        return units
    }
}

struct KoRegroupExtractedMethod {
    let name: String
    let uniqueKey: String
    let file: String
    let sourceText: String
    let signatureText: String
    let bodyText: String
    let params: [KoParamSpec]
    let returnTypeText: String?
    let localNames: Set<String>
    let isProtocolRequirement: Bool
    let protocolName: String?
    let needsKernelInstance: Bool
    let hasObjcAttribute: Bool
    let availabilityAttributes: [String]
    let isOverride: Bool
    let extendedType: String?
    let inExtension: Bool
}

struct KoRegroupMethodPlan {
    let method: KoRegroupExtractedMethod
    let classIndex: Int
    let wrapStyle: KoRegroupWrapStyle
    let syntheticParams: [KoParamSpec]
    let comment: String?
}

enum KoRegroupClassVisibility: String {
    case external
    case `internal`
}

struct KoRegroupClassPlan {
    let index: Int
    let className: String
    let fileName: String
    let typeKind: KoRegroupTypeKind
    let form: KoRegroupClassForm
    let koSingletonName: String
    let koKernelPropertyName: String
    let initParamName: String
    let koKernelHolderName: String?
    let hostContainer: KoRegroupHostContext?
    let visibility: KoRegroupClassVisibility?
    /// 随机指定的系统父类（如 UIView、UIResponder）；与 delegate 专用类无关。
    let superclass: String?
    let protocols: [String]
    /// L1 `KoKernel` holder 用协议类型时生成并写入 `protocols`。
    let holderProtocolName: String?
    let methods: [KoRegroupMethodPlan]
    let imports: Set<String>

    var needsObjCRuntime: Bool {
        typeKind == .class && methods.contains { $0.method.hasObjcAttribute || $0.method.name.hasPrefix("ko_objc_") }
    }

    /// L1 holder 随机协议化：`ko_objc_*` / `@objc` 方法须落在具体类上，否则 `#selector` 会找不到实现。
    var isProtocolHolderEligible: Bool {
        form == .instance
            && hostContainer == nil
            && koKernelHolderName != nil
            && !methods.contains { $0.method.hasObjcAttribute || $0.method.name.hasPrefix("ko_objc_") }
    }

    /// 生成 `override init` / `super.init` / `init?(coder:)` 等。
    var needsExplicitSuperInit: Bool {
        guard typeKind == .class else { return false }
        if superclass != nil { return true }
        return needsObjCRuntime
    }

    var isLayer2: Bool { hostContainer != nil }
}

/// Layer-2 regroup host (a KoR* class that receives sub-class holder properties).
struct KoRegroupHostContext {
    let className: String
    let fileName: String
    let form: KoRegroupClassForm
    let singletonName: String?
    let kernelHolderName: String?
    let kernelPropertyName: String
    /// First parameter name of `init(_: KoKernel)` on instance hosts, e.g. `value` in `init(value: KoKernel)`.
    let kernelInitParamName: String?
}

struct KoRegroupHostFacadeMethod {
    let signature: String
    let holderName: String
    let callArgs: String
    let returnPrefix: String
    let isStatic: Bool
    let availabilityAttributes: [String]
}

struct KoRegroupHostFacadePatch {
    let hostClassName: String
    let fileName: String
    var methods: [KoRegroupHostFacadeMethod]
}

struct KoRegroupPlan {
    let seedLabel: String
    let seedValue: UInt64
    let layer: Int
    let classCount: Int
    let classes: [KoRegroupClassPlan]
    let methodRouting: [String: KoRegroupMethodRoute]
    let objcMethodRouting: [String: KoRegroupObjcRoute]
    let delegateClasses: [KoRegroupDelegateClassPlan]
    let anchorMethods: Set<String>
    let containerPatches: [KoRegroupContainerPatch]
    let hostFacadePatches: [KoRegroupHostFacadePatch]
}

struct KoRegroupContainerPatch {
    let containerClassName: String
    let fileName: String
    var holderAssignments: [KoRegroupHolderAssignment]
}

struct KoRegroupObjcRoute {
    let methodName: String
    let className: String
    let selectorType: String
    let targetAccessPath: String
}

struct KoRegroupMethodRoute {
    let methodName: String
    let className: String
    let accessPath: String
    let form: KoRegroupClassForm
    let wrapStyle: KoRegroupWrapStyle
    let syntheticParams: [KoParamSpec]
    let originalParams: [KoParamSpec]
}

enum KoRegroupRoutingMerge {
    /// ko_* 全局唯一：同 key 冲突时 incoming 覆盖（L2 搬迁后 className/accessPath 以最新 plan 为准）。
    static func prefer(existing: KoRegroupMethodRoute, incoming: KoRegroupMethodRoute) -> KoRegroupMethodRoute {
        incoming
    }
}

struct KoRegroupDelegateClassPlan {
    let className: String
    let fileName: String
    let protocols: [String]
    let koSingletonName: String
    let koKernelPropertyName: String
    let initParamName: String
    let koKernelHolderName: String
    let systemMethods: [KoRegroupDelegateMethodPlan]
    let imports: Set<String>
}

struct KoRegroupDelegateMethodPlan {
    let protocolName: String
    let methodName: String
    let signatureText: String
    let sourceText: String
    let logicMethod: String?
    let comment: String?
}

struct KoRegroupReport {
    let seedLabel: String
    let seedValue: UInt64
    let phase: KoRegroupTransformPhase
    let dryRun: Bool
    let layerCount: Int
    let classCount: Int
    let movedMethods: Int
    let generatedFiles: Int
    let modifiedFiles: Int
    let formattedFiles: Int
    let delegateProtocolsMoved: Int
    let postPatchResults: [KoRegroupPostPatchResult]
    let delegatePlacements: [String: String]
    let plans: [KoRegroupPlan]

    var plan: KoRegroupPlan { plans.last ?? plans[0] }

    func summaryText() -> String {
        var lines: [String] = []
        lines.append("KoAst regroup report")
        lines.append("seed=\(seedLabel) seed_value=\(seedValue) phase=\(phase.rawValue)")
        lines.append("mode=\(dryRun ? "dry-run" : "in-place") layers=\(layerCount)")
        if phase == .restructure {
            lines.append("restructure_only=true (layer1+layer2 move methods; wrap=direct only)")
        } else if phase == .wrap {
            lines.append("wrap_only=true (syntheticParams/implWrapper on existing restructure layout)")
        }
        lines.append("classes=\(classCount) moved_methods=\(movedMethods) generated_files=\(generatedFiles) modified_files=\(modifiedFiles) formatted_files=\(formattedFiles)")
        lines.append("delegate_protocols_moved=\(delegateProtocolsMoved)")
        if !postPatchResults.isEmpty {
            lines.append("post_patches=\(postPatchResults.count)")
            for patch in postPatchResults where !patch.modifiedFiles.isEmpty || !patch.deletedFiles.isEmpty {
                if patch.scatterAssignments.isEmpty {
                    lines.append("  [\(patch.name)] modified=\(patch.modifiedFiles.joined(separator: ",")) created=\(patch.createdFiles.joined(separator: ",")) deleted=\(patch.deletedFiles.joined(separator: ","))")
                } else {
                    let detail = patch.scatterAssignments.sorted(by: { $0.key < $1.key })
                        .map { "\($0.key):\($0.value.joined(separator: "+"))" }
                        .joined(separator: " ")
                    lines.append("  [\(patch.name)] \(detail) deleted=\(patch.deletedFiles.joined(separator: ","))")
                }
            }
        }
        for plan in plans {
            lines.append("")
            lines.append("--- layer \(plan.layer) ---")
            for cls in plan.classes {
                let vis = cls.visibility.map { " vis=\($0.rawValue)" } ?? ""
                let inherit = cls.superclass.map { " super=\($0)" } ?? ""
                lines.append("[\(cls.className)] kind=\(cls.typeKind.rawValue) form=\(cls.form.rawValue) methods=\(cls.methods.count) file=\(cls.fileName)\(vis)\(inherit)")
                for m in cls.methods {
                    lines.append("  \(m.method.name) wrap=\(m.wrapStyle.rawValue)")
                }
            }
            for d in plan.delegateClasses {
                let host = delegatePlacements[d.className] ?? d.fileName
                lines.append("[\(d.className)] delegate protocols=\(d.protocols.joined(separator: ",")) file=\(host)")
            }
        }
        return lines.joined(separator: "\n")
    }
}

enum KoRegroupAnchor {
    static let kernelStateMethods: Set<String> = [
        "ko_get", "ko_set", "ko_getHost", "ko_setHost", "ko_attachHost",
        "ko_dict", "ko_flag", "ko_flagHost",
    ]

    static let kernelMainMethods: Set<String> = [
        "ko_configHUD", "ko_hostView", "ko_makeHost", "ko_makeWebHost", "ko_makeLoginHost",
        "ko_loginRootViewController", "ko_makeNavigation", "ko_activateHost",
        "ko_installContent", "ko_secureContainer", "ko_networkMonitor",
    ]

    /// Startup side effects belong in `ko_loginRootViewController`, not `KoKernel.init()`.
    static let kernelBootstrapMethods: Set<String> = [
        "ko_configHUD", "ko_bootstrap", "ko_ordersLoad",
    ]

    /// 实例状态属性：旧版 `ko_ctxKey`；新版 `ko_store` / `ko_hostStores`。
    static let kernelPropertyRefs: Set<String> = [
        "ko_syncLock", "ko_ctxKey", "ko_store", "ko_hostStores",
    ]

    static func shouldKeepOnKernel(_ method: KoRegroupExtractedMethod) -> String? {
        if method.isOverride { return "override" }
        if method.isProtocolRequirement { return nil }
        if let type = method.extendedType, type.hasPrefix("KoR") { return nil }
        if method.extendedType != nil && method.extendedType != "KoKernel" { return "non_kernel_extension" }
        return nil
    }
}

enum KoRegroupSyncCluster {
    static let coreMethodNames: Set<String> = [
        "ko_attachHost", "ko_dict", "ko_getHost", "ko_setHost",
        "ko_get", "ko_set", "ko_flagHost", "ko_flag",
    ]

    /// Keep `ko_set` / `ko_setImpl` (and similar pairs) on the same anchor/movable side.
    static func expandClusterNames(_ names: Set<String>) -> Set<String> {
        var result = names
        for name in names {
            if let companion = KoRegroupMethodPairing.implCompanionName(for: name) {
                result.insert(companion)
            }
        }
        return result
    }

    static func usesCluster(_ method: KoRegroupExtractedMethod) -> Bool {
        if coreMethodNames.contains(method.name) { return true }
        return KoRegroupAnchor.kernelPropertyRefs.contains { prop in
            method.bodyText.contains("self.\(prop)")
                || method.bodyText.contains("self?.\(prop)")
                || method.bodyText.contains("\(prop).lock")
                || method.bodyText.contains("\(prop),")
        }
    }

    static func resolve(
        methods: [KoRegroupExtractedMethod],
        rng: inout KoSeededRNG
    ) -> (movable: [KoRegroupExtractedMethod], anchored: Set<String>, sameBucket: Set<String>) {
        let clusterMembers = methods.filter { usesCluster($0) }
        let clusterNames = expandClusterNames(Set(clusterMembers.map(\.name)))
        guard !clusterNames.isEmpty else {
            let movable = methods.filter { KoRegroupAnchor.shouldKeepOnKernel($0) == nil }
            let anchored = Set(methods.compactMap { KoRegroupAnchor.shouldKeepOnKernel($0) != nil ? $0.name : nil })
            return (movable, anchored, [])
        }

        let otherAnchored = Set(
            methods.compactMap { method -> String? in
                guard KoRegroupAnchor.shouldKeepOnKernel(method) != nil else { return nil }
                return method.name
            }
        )

        if rng.chance(50) {
            let movable = methods.filter {
                KoRegroupAnchor.shouldKeepOnKernel($0) == nil || clusterNames.contains($0.name)
            }
            return (movable, otherAnchored, clusterNames)
        }

        let movable = methods.filter {
            KoRegroupAnchor.shouldKeepOnKernel($0) == nil && !clusterNames.contains($0.name)
        }
        return (movable, otherAnchored.union(clusterNames), [])
    }
}

enum KoRegroupImportMap {
    static func imports(for types: Set<String>) -> Set<String> {
        var result: Set<String> = []
        let rules: [(Set<String>, String)] = [
            (["UIView", "UIViewController", "UIColor", "UILabel", "UITextField", "UINavigationController",
              "UIGestureRecognizer", "UIScreenEdgePanGestureRecognizer", "UIApplication", "UIDevice",
              "UIProgressView", "UIResponder", "CALayer", "CAGradientLayer", "CATransaction", "CGFloat"], "import UIKit"),
            (["WKWebView", "WKWebViewConfiguration", "WKNavigation", "WKNavigationDelegate", "WKUIDelegate",
              "WKScriptMessage", "WKScriptMessageHandler", "WKUserContentController", "WKUserScript",
              "WKWebpagePreferences", "WKPreferences", "WKProcessPool", "WKWebsiteDataStore", "WKFrameInfo",
              "WKSecurityOrigin", "WKMediaCaptureType", "WKPermissionDecision"], "@preconcurrency import WebKit"),
            (["SKPaymentQueue", "SKPaymentTransaction", "SKProductsRequest", "SKProductsResponse",
              "SKProduct", "SKMutablePayment", "SKPayment", "SKReceiptRefreshRequest", "SKError", "SKStoreReviewController"], "import StoreKit"),
            (["ADJAttribution", "ADJEvent", "ADJConfig", "ADJEnvironmentProduction", "ADJEnvironmentSandbox",
              "AdjustDelegate", "Adjust"], "import Adjust"),
            (["NWPathMonitor", "NWPath"], "import Network"),
            (["SFSafariViewController"], "import SafariServices"),
            (["SVProgressHUD"], "import SVProgressHUD"),
            (["JSONSerialization"], "import Foundation"),
        ]
        for (tokens, importLine) in rules {
            if !types.intersection(tokens).isEmpty {
                result.insert(importLine)
            }
        }
        if result.isEmpty || types.contains("String") || types.contains("Data") || types.contains("Date") {
            result.insert("import Foundation")
        }
        if types.contains("kCCDecrypt") || types.contains("kCCEncrypt") || types.contains("CCCrypt")
            || types.contains("kCCKeySizeAES256") || types.contains("kCCBlockSizeAES128")
            || types.contains("kCCAlgorithmAES") || types.contains("kCCOptionPKCS7Padding")
            || types.contains("kCCOptionECBMode") || types.contains("kCCSuccess")
            || types.contains("CCOperation") || types.contains("CCAlgorithm") || types.contains("CCOptions")
            || types.contains("CommonCrypto") {
            result.insert("import CommonCrypto")
        }
        if types.contains("AppEvents") || types.contains("ApplicationDelegate") {
            result.insert("import FBSDKCoreKit")
        }
        return result
    }
}
