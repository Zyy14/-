import Foundation

enum KoReturnWrapCollectionKind: String, CaseIterable, Equatable {
    case array
    case dictionary
    case tuple
    case set
}

/// 调用点从包装返回值中取出原类型的后缀表达式（不含前导 `.`，以 `[` 或 `(` 开头时直接拼接）。
struct KoReturnWrapAccess: Equatable {
    let suffix: String
}

struct KoReturnWrapExtraSchema: Equatable {
    let key: String
    let typeText: String
}

/// 某次 `return` 包裹时生成的额外槽位（含随机字面量）。
struct KoReturnWrapExtraSlot: Equatable {
    let key: String
    let typeText: String
    let literal: String
}

struct KoReturnWrapCarrierPlan: Equatable {
    let structName: String
    let payloadProperty: String
    let payloadType: String
    let extraProperties: [KoReturnWrapExtraSchema]
    /// seed 驱动：carrier 随机为 `struct` 或 `class`。
    let isClass: Bool

    init(
        structName: String,
        payloadProperty: String,
        payloadType: String,
        extraProperties: [KoReturnWrapExtraSchema],
        isClass: Bool = false
    ) {
        self.structName = structName
        self.payloadProperty = payloadProperty
        self.payloadType = payloadType
        self.extraProperties = extraProperties
        self.isClass = isClass
    }
}

enum KoReturnWrapCarrierWrapOutcome: Equatable {
    case expression(String)
    case statements([String])
}

enum KoReturnWrapStrategy: Equatable {
    /// 原 `Void` 方法改为有返回值；每个裸 `return` / 隐式结束处按 `literalSeed` 独立随机补字面量。
    case voidToTyped(newReturnType: String, literalSeed: UInt64)
    /// 集合包裹原返回值；`wrapSeed` 驱动每个 `return` 点独立随机 extras。
    case collection(
        kind: KoReturnWrapCollectionKind,
        extraSchemas: [KoReturnWrapExtraSchema],
        wrapSeed: UInt64,
        access: KoReturnWrapAccess
    )
    /// 新 struct/class 包裹原返回值；`wrapSeed` 驱动每个 `return` 点独立随机额外属性值。
    case carrier(KoReturnWrapCarrierPlan, wrapSeed: UInt64, access: KoReturnWrapAccess)
}

struct KoReturnWrapCollectedMethod: Equatable {
    let name: String
    let file: String
    let isStatic: Bool
    let hasObjcAttribute: Bool
    let isOverride: Bool
    let returnTypeText: String?

    var isVoid: Bool { returnTypeText == nil }
}

struct KoReturnWrapPlan: Equatable {
    let method: KoReturnWrapCollectedMethod
    let strategy: KoReturnWrapStrategy

    var methodKey: String {
        KoReturnWrapPlanCatalog.key(name: method.name, isStatic: method.isStatic)
    }
}

struct KoReturnWrapPlannerResult: Equatable {
    let voidEligible: Int
    let voidPicked: Int
    let valueEligible: Int
    let valuePicked: Int
    let plans: [KoReturnWrapPlan]
}

struct KoReturnWrapTransformReport: Equatable {
    let seedLabel: String
    let seedValue: UInt64
    let dryRun: Bool
    let voidEligible: Int
    let voidPicked: Int
    let valueEligible: Int
    let valuePicked: Int
    let appliedMethods: Int
    let carrierTypes: Int
    let modifiedFiles: Int
    let writtenFiles: Int

    func summaryText() -> String {
        var lines: [String] = []
        lines.append("KoAst return-wrap report")
        lines.append("seed=\(seedLabel) seed_value=\(seedValue) mode=\(dryRun ? "dry-run" : "in-place")")
        lines.append(
            "void_eligible=\(voidEligible) void_picked=\(voidPicked) "
                + "value_eligible=\(valueEligible) value_picked=\(valuePicked)"
        )
        lines.append(
            "applied_methods=\(appliedMethods) carrier_types=\(carrierTypes) "
                + "modified_files=\(modifiedFiles) written_files=\(writtenFiles)"
        )
        return lines.joined(separator: "\n")
    }
}

enum KoReturnWrapPlanCatalog {
    static func key(name: String, isStatic: Bool) -> String {
        isStatic ? "static|\(name)" : "instance|\(name)"
    }

    static func build(plans: [KoReturnWrapPlan]) -> [String: KoReturnWrapPlan] {
        Dictionary(plans.map { ($0.methodKey, $0) }, uniquingKeysWith: { first, _ in first })
    }
}
