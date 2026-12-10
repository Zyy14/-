import Foundation
import SwiftSyntax

enum KoParamTransformMode: Equatable {
    case unchanged
    case augment
    case wrap(KoParamWrapKind)
    /// 按已声明的完整签名补齐调用点（regroup 结束后使用）。
    case syncSignature
}

struct KoParamSpec: Equatable {
    let label: String
    let name: String
    let typeText: String
    /// Literal expression passed at call sites for synthetic params (not emitted as a default argument).
    let defaultValue: String?
    let isSynthetic: Bool
    let isClosure: Bool
    let isInout: Bool
    /// Expanded template lines inserted at the start of the method body (synthetic only).
    let useStatements: [String]

    var isUnlabeled: Bool { label == "_" }

    /// `completion: @escaping …` 为 trailing closure；`_ retry: @escaping …` 在调用点以 `(retry)` 传递。
    var isTrailingClosureParam: Bool { isClosure && !isUnlabeled }

    /// 调用点须以 `(expr)` / label 传递的形参（不含 trailing-only closure）。
    var isCallSiteRegularParam: Bool { !isTrailingClosureParam }

    /// Synthetic params have no default in the signature; `defaultValue` holds the call-site literal.
    var signatureDefaultSuffix: String {
        guard !isSynthetic, let defaultValue else { return "" }
        return " = \(defaultValue)"
    }
}

extension Collection where Element == KoParamSpec {
    var callSiteRegularParams: [Element] { filter(\.isCallSiteRegularParam) }
}

struct KoParamTransformPlan: Equatable {
    let methodName: String
    let originalParams: [KoParamSpec]
    let params: [KoParamSpec]
    let mode: KoParamTransformMode
    /// 声明是否为 static（用于区分同名重载）。
    let isStatic: Bool
    /// 是否来自优先批处理（不参与后续参数打乱/增参）。
    let isPriorityBatch: Bool
    /// 参数包装时在方法体头部插入的解包语句。
    let unwrapStatements: [String]
    /// 包装前的常规参数（用于调用点聚合）。
    let wrappedSourceParams: [KoParamSpec]
    /// 规划期记录的显式实参映射（augment / rename / shuffle / wrap）。
    let argumentMapping: KoParamArgumentMapping?

    init(
        methodName: String,
        originalParams: [KoParamSpec],
        params: [KoParamSpec],
        mode: KoParamTransformMode,
        isStatic: Bool,
        isPriorityBatch: Bool,
        unwrapStatements: [String],
        wrappedSourceParams: [KoParamSpec],
        argumentMapping: KoParamArgumentMapping? = nil
    ) {
        self.methodName = methodName
        self.originalParams = originalParams
        self.params = params
        self.mode = mode
        self.isStatic = isStatic
        self.isPriorityBatch = isPriorityBatch
        self.unwrapStatements = unwrapStatements
        self.wrappedSourceParams = wrappedSourceParams
        self.argumentMapping = argumentMapping
    }

    /// 在 planner 产出 plan 后立即记录映射表。
    func withRecordedArgumentMapping() -> KoParamTransformPlan {
        guard argumentMapping == nil else { return self }
        guard let mapping = KoParamArgumentMapping.record(from: self) else { return self }
        return KoParamTransformPlan(
            methodName: methodName,
            originalParams: originalParams,
            params: params,
            mode: mode,
            isStatic: isStatic,
            isPriorityBatch: isPriorityBatch,
            unwrapStatements: unwrapStatements,
            wrappedSourceParams: wrappedSourceParams,
            argumentMapping: mapping
        )
    }

    /// 是否应走显式映射 sync（跳过 patchDictionary 推测）。
    var usesExplicitArgumentMapping: Bool {
        argumentMapping != nil
    }

    var changed: Bool {
        switch mode {
        case .unchanged:
            return false
        case .augment:
            return fingerprint(originalParams) != fingerprint(params)
        case .wrap, .syncSignature:
            return true
        }
    }

    private func fingerprint(_ params: [KoParamSpec]) -> String {
        params.map {
            "\($0.label)|\($0.name)|\($0.typeText)|\($0.defaultValue ?? "")|\($0.isSynthetic)|\($0.isInout)"
        }.joined(separator: ";")
    }
}

struct KoParamTransformPlannerStats: Equatable {
    let wrapEligibleCount: Int
    var priorityBatchCount: Int = 0
    /// `--phase wrap` 时本次实际抽中并包装的方法数（≤ wrapEligibleCount）。
    var wrapPickedCount: Int? = nil
    /// `--phase rename` 时可改名的方法数（未包装、有常规参数）。
    var renameEligibleCount: Int? = nil
    /// `--phase rename` 时本次随机抽中并改名的方法数。
    var renamePickedCount: Int? = nil
    /// `--phase augment` 时可增参的方法数（未包装、有 room）。
    var augmentEligibleCount: Int? = nil
    /// `--phase augment` 时本次随机抽中并增参的方法数。
    var augmentPickedCount: Int? = nil
    /// `--phase shuffle` 时可打乱的方法数（未包装、常规参数≥2）。
    var shuffleEligibleCount: Int? = nil
    /// `--phase shuffle` 时本次随机抽中并打乱的方法数。
    var shufflePickedCount: Int? = nil
}

struct KoCollectedMethod {
    let name: String
    let file: String
    let params: [KoParamSpec]
    let localNames: Set<String>
    let hasObjcAttribute: Bool
    let isOverride: Bool
    let isStatic: Bool
}

enum KoBasicParamType: CaseIterable {
    case int
    case string
    case bool
    case double
    case uint
    case cgFloat

    var typeText: String {
        switch self {
        case .int: return "Int"
        case .string: return "String"
        case .bool: return "Bool"
        case .double: return "Double"
        case .uint: return "UInt"
        case .cgFloat: return "CGFloat"
        }
    }

    var templateKey: String {
        switch self {
        case .int: return "int"
        case .string: return "string"
        case .bool: return "bool"
        case .double: return "double"
        case .uint: return "uint"
        case .cgFloat: return "cgfloat"
        }
    }

    func callLiteral(rng: inout KoSeededRNG) -> String {
        switch self {
        case .int: return "\(rng.nextInt(upperBound: 7) + 1)"
        case .string:
            let suffix = String(format: "%02X", rng.nextInt(upperBound: 0x100))
            return "\"\(suffix)\""
        case .bool: return rng.chance(50) ? "true" : "false"
        case .double: return String(format: "%.3f", Double(rng.nextInt(upperBound: 1000)) / 1000.0)
        case .uint: return "\(rng.nextInt(upperBound: 8) + 1)"
        case .cgFloat: return String(format: "%.2f", Double(rng.nextInt(upperBound: 100)) / 10.0)
        }
    }

    func defaultValue(rng: inout KoSeededRNG) -> String {
        callLiteral(rng: &rng)
    }
}
