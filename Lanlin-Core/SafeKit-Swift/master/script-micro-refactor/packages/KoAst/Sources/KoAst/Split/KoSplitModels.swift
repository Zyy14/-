import Foundation

enum KoSplitStyle: String {
    case method
    case closure
}

struct KoSplitBlock: Hashable {
    let id: String
    let methodName: String
    let helperName: String
    let filePath: String
    let startMarkerLine: Int
    let endMarkerLine: Int
    let bodyStartLine: Int
    let bodyEndLine: Int
    let bodyText: String
    let codeLineCount: Int
    let inSignature: String
    let outSignature: String
    /// `out:... bind:name` 拆分后 `let name = helper(...)` 的变量名
    let resultBind: String?
    let closureAllowed: Bool
    let hasTopLevelReturn: Bool
}

struct KoSplitPlan {
    let block: KoSplitBlock
    let style: KoSplitStyle
    let extraClosureParam: KoSplitExtraParam?
}

struct KoSplitExtraParam {
    let name: String
    let typeText: String
    let defaultValue: String
    /// 从 closure_extra_templates 展开后的语句；空则回退 UserDefaults 写入
    let useStatements: [String]
    /// 模板语句插入闭包体的行索引（0…bodyLineCount，含末尾）
    let useStatementInsertIndex: Int
}

struct KoSplitTransformConfig: Equatable {
    /// eligible 块中本次至少拆分比例（含），0–100
    let minSelectPercent: Int
    /// eligible 块中本次至多拆分比例（含），0–100
    let maxSelectPercent: Int
    /// 本次选中块里 closure 占比上限（严格小于该值），默认 40 表示 closure < 40%
    let maxClosurePercent: Int
    let extraClosureParamProbabilityPercent: Int
    let closureExtraParamUse: KoAstParamUseConfig

    static let fallback = KoSplitTransformConfig(
        minSelectPercent: 15,
        maxSelectPercent: 60,
        maxClosurePercent: 40,
        extraClosureParamProbabilityPercent: 70,
        closureExtraParamUse: KoAstParamUseConfig(
            maxPerTemplateGroup: 15,
            insertProbabilityPercent: 80
        )
    )
}

struct KoSplitPlanResult {
    let eligibleCount: Int
    /// 在 [min%, max%] 范围内随机得到的本次拆分块数
    let targetCount: Int
    let plans: [KoSplitPlan]
    let closureExtraTemplateSummary: String
}

struct KoSplitFunctionSpan {
    let name: String
    let startLine: Int
    let endLine: Int
    /// Line number of the closing `}` for the enclosing type/extension (helpers insert above it).
    let helperInsertLine: Int
    /// `Void` when the enclosing function has no return clause.
    let returnTypeText: String
}

struct KoSplitTransformReport {
    let seedLabel: String
    let seedValue: UInt64
    let dryRun: Bool
    let eligibleBlocks: Int
    let targetBlocks: Int
    let selectedBlocks: Int
    let methodSplits: Int
    let closureSplits: Int
    let modifiedFiles: Int
    let writtenFiles: Int
    let details: [String]
    let closureExtraTemplateSummary: String

    func summaryText() -> String {
        var lines: [String] = []
        lines.append("KoAst split transform report")
        lines.append("seed=\(seedLabel) seed_value=\(seedValue)")
        lines.append("mode=\(dryRun ? "dry-run" : "in-place")")
        lines.append("eligible_blocks=\(eligibleBlocks) target_blocks=\(targetBlocks)")
        let closurePct = selectedBlocks > 0 ? (closureSplits * 100) / selectedBlocks : 0
        lines.append(
            "selected=\(selectedBlocks) method=\(methodSplits) closure=\(closureSplits) closure_percent=\(closurePct)%"
        )
        lines.append("modified_files=\(modifiedFiles) written_files=\(writtenFiles)")
        if !closureExtraTemplateSummary.isEmpty {
            lines.append("closure_extra_templates: \(closureExtraTemplateSummary)")
        }
        if !details.isEmpty {
            lines.append("")
            for item in details.sorted() {
                lines.append(item)
            }
        }
        return lines.joined(separator: "\n")
    }
}
