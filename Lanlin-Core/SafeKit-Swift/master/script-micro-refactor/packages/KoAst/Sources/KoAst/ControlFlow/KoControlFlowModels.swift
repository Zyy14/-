import Foundation
import SwiftSyntax

// MARK: - Config

struct KoControlFlowTransformConfig: Equatable {
    let minSelectPercent: Int
    let maxSelectPercent: Int
    let maxPerMethod: Int
    let maxElseBodyLines: Int
    let maxSwitchCases: Int
    let allowGuardBindings: Bool
    let sentinelPool: [String]
    let enabledPatternIDs: Set<String>
    let familyWeights: [String: Int]

    static let fallback = KoControlFlowTransformConfig(
        minSelectPercent: 20,
        maxSelectPercent: 80,
        maxPerMethod: 10,
        maxElseBodyLines: 25,
        maxSwitchCases: 18,
        allowGuardBindings: true,
        sentinelPool: ["_k0", "p1", "r7", "__skip", "idle", "b0", "b1", "b2"],
        enabledPatternIDs: Set(KoControlFlowPatternID.allCases.map(\.rawValue)),
        familyWeights: [
            "flag_switch": 14,
            "if_dispatch": 22,
            "pipe_stage": 10,
            "multi_branch": 8,
            "defer_iife": 5,
            "defer_if": 10,
            "optional_array": 5,
            "optional_if": 10,
            "bit_if": 10,
            "tuple_switch": 5,
            "guard_indirect": 6,
            "guard_dispatch": 14,
            "switch_indirect": 4,
        ]
    )
}

// MARK: - Construct / site

enum KoControlFlowConstruct: Equatable {
    case ifChain
    /// `tailSources` 为 guard 之后、同 block 内需纳入成功路径的语句源码。
    case guardStmt(elseBody: String, tailSources: [String], guardUtf8EndOffset: Int)
    case switchExpr(subject: String)
}

enum KoControlFlowSiteKind: String, Equatable {
    case simpleIf
    case ifElse
    case ifElseIfChain
    case guardBool
    case guardBinding
    case switchStmt
}

struct KoControlFlowBranch: Equatable {
    /// `nil` 表示最终 `else` / `default` 分支（无条件）。
    let conditionText: String?
    let bodySource: String
    let bodyLineCount: Int
    /// switch 多 label 合一 case 时的 match 表达式列表（已含引号的 literal）。
    let switchLabels: [String]
    let isDefaultCase: Bool

    init(
        conditionText: String?,
        bodySource: String,
        bodyLineCount: Int,
        switchLabels: [String] = [],
        isDefaultCase: Bool = false
    ) {
        self.conditionText = conditionText
        self.bodySource = bodySource
        self.bodyLineCount = bodyLineCount
        self.switchLabels = switchLabels
        self.isDefaultCase = isDefaultCase
    }
}

struct KoControlFlowSite: Equatable {
    let id: String
    let filePath: String
    let methodName: String
    /// 所在 `ko_*` 方法声明的返回类型；`nil` 表示 `Void`。
    let returnTypeText: String?
    let construct: KoControlFlowConstruct
    let kind: KoControlFlowSiteKind
    let depth: Int
    let startLine: Int
    let utf8Offset: Int
    let utf8EndOffset: Int
    let branches: [KoControlFlowBranch]
    let conditionCount: Int

    var lookupKey: String {
        "\(filePath):\(utf8Offset)"
    }

    var utf8Range: Range<Int> {
        utf8Offset..<max(utf8EndOffset, utf8Offset + 1)
    }

    func replacementUtf8Range(for pattern: KoControlFlowPatternID) -> Range<Int> {
        switch (construct, pattern) {
        case (.guardStmt(_, _, let guardEnd), .gd01),
             (.guardStmt(_, _, let guardEnd), .gd03):
            // GD01/GD03：tail 保留在 guard 改写之后，仅替换 guard 语句本身。
            return utf8Offset..<max(guardEnd, utf8Offset + 1)
        default:
            return utf8Range
        }
    }

    func overlaps(_ other: KoControlFlowSite) -> Bool {
        overlapUtf8Range.overlaps(other.overlapUtf8Range)
    }

    /// 用于 planner 去重：guard 的 tail 可与后续独立站点共存（GD01/GD03 不改写 tail）。
    var overlapUtf8Range: Range<Int> {
        switch construct {
        case .guardStmt(_, _, let guardEnd):
            return utf8Offset..<max(guardEnd, utf8Offset + 1)
        default:
            return utf8Range
        }
    }
}

struct KoControlFlowPlan: Equatable {
    let site: KoControlFlowSite
    let patternID: KoControlFlowPatternID
    let flagName: String
    let sentinels: [String]
    let carrierKind: KoControlFlowCarrierKind
}

struct KoControlFlowPlanResult {
    let eligibleCount: Int
    let targetCount: Int
    let plans: [KoControlFlowPlan]
    let skippedOverlap: Int
    let skippedInvalid: Int
}

struct KoControlFlowTransformReport {
    let seedLabel: String
    let seedValue: UInt64
    let dryRun: Bool
    let eligibleSites: Int
    let targetSites: Int
    let appliedSites: Int
    let skippedOverlap: Int
    let skippedInvalid: Int
    let modifiedFiles: Int
    let writtenFiles: Int
    let details: [String]

    func summaryText() -> String {
        var lines: [String] = []
        lines.append("KoAst control-flow transform report")
        lines.append("seed=\(seedLabel) seed_value=\(seedValue)")
        lines.append("mode=\(dryRun ? "dry-run" : "in-place")")
        lines.append("eligible_sites=\(eligibleSites) target_sites=\(targetSites)")
        lines.append("applied_sites=\(appliedSites)")
        if skippedOverlap > 0 || skippedInvalid > 0 {
            lines.append("skipped_overlap=\(skippedOverlap) skipped_invalid=\(skippedInvalid)")
        }
        lines.append("modified_files=\(modifiedFiles) written_files=\(writtenFiles)")
        if !details.isEmpty {
            lines.append("")
            for item in details.sorted() {
                lines.append(item)
            }
        }
        return lines.joined(separator: "\n")
    }
}
