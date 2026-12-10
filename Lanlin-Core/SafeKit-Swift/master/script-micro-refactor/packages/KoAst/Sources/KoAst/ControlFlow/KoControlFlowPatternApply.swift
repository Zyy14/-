import Foundation
import SwiftParser
import SwiftSyntax

enum KoControlFlowSyntaxBuilder {
    static func parseBlock(_ source: String) -> CodeBlockItemListSyntax? {
        let trimmed = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return CodeBlockItemListSyntax([]) }
        let wrapped = "func _ko_cf_block() {\n\(trimmed)\n}"
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoCFWrap.swift"),
            relativePath: "KoCFWrap.swift",
            text: wrapped
        )
        let tree = KoSyntaxParser.parse(file: file)
        guard let funcDecl = tree.statements.first?.item.as(FunctionDeclSyntax.self),
              let body = funcDecl.body
        else { return nil }
        return body.statements
    }

    /// 从语句 `leadingTrivia` 提取水平缩进（不含换行），用于嵌套闭包内写回对齐。
    static func statementIndentPrefix(from trivia: Trivia) -> String {
        trivia.pieces.compactMap { piece in
            switch piece {
            case .spaces(let count):
                return String(repeating: " ", count: count)
            case .tabs(let count):
                return String(repeating: "\t", count: count)
            default:
                return nil
            }
        }.joined()
    }
}

enum KoControlFlowPatternApply {
    private enum CarrierLookupContext {
        static var source: String?
    }

    /// switch 各 case 体均含 `return` 时，`default` 须返回与函数签名兼容的字面量（不能裸 `nil` 给非 Optional）。
    private static func switchDefaultLines(
        for branches: [KoControlFlowBranch],
        returnTypeText: String?
    ) -> [String] {
        guard branches.allSatisfy({
            KoControlFlowSyntaxAnalysis.statementsContainReturn(inSource: $0.bodySource)
        }) else {
            return ["default:", "    break"]
        }
        guard let literal = KoReturnWrapLiteralFactory.unreachableReturnLiteral(
            for: returnTypeText,
            carrierLookupSource: CarrierLookupContext.source
        ) else {
            return ["default:", "    return"]
        }
        return ["default:", "    return \(literal)"]
    }

    static func rewrite(
        plan: KoControlFlowPlan,
        statementLeadingTrivia: Trivia = [],
        carrierLookupSource: String? = nil
    ) -> CodeBlockItemListSyntax? {
        let prefix = KoControlFlowSyntaxBuilder.statementIndentPrefix(from: statementLeadingTrivia)
        guard let source = rewriteSource(
            plan: plan,
            baseIndent: prefix,
            carrierLookupSource: carrierLookupSource
        ) else { return nil }
        guard let parsed = KoControlFlowSyntaxBuilder.parseBlock(source) else { return nil }
        guard !statementLeadingTrivia.isEmpty else { return parsed }

        var items = Array(parsed)
        items[0] = items[0].with(\.leadingTrivia, statementLeadingTrivia)
        return CodeBlockItemListSyntax(items)
    }

    /// 生成带列缩进的源码文本；写回时优先 UTF-8 贴片以保留 switch case 等内部缩进。
    /// `omitFirstLineBaseIndent`：贴片首行沿用原行已有列缩进，避免重复叠加。
    static func rewriteSource(
        plan: KoControlFlowPlan,
        baseIndent: String = "",
        omitFirstLineBaseIndent: Bool = false,
        carrierLookupSource: String? = nil
    ) -> String? {
        guard KoControlFlowSafety.flagNameIsValid(plan.flagName) else { return nil }
        guard plan.sentinels.allSatisfy(KoControlFlowSafety.sentinelIsValid) else { return nil }
        let lines = generateLines(plan: plan, carrierLookupSource: carrierLookupSource)
        guard !lines.isEmpty else { return nil }
        let rawSource = lines.joined(separator: "\n")
        guard KoControlFlowSafety.validatesAsBlock(rawSource) else { return nil }
        return prefixLines(lines, baseIndent: baseIndent, omitFirstLineBaseIndent: omitFirstLineBaseIndent)
    }

    private static func prefixLines(
        _ lines: [String],
        baseIndent: String,
        omitFirstLineBaseIndent: Bool = false
    ) -> String {
        var firstEmitted = true
        return lines.compactMap { line -> String? in
            guard !line.trimmingCharacters(in: .whitespaces).isEmpty else { return nil }
            let relativeIndent = line.prefix(while: { $0 == " " }).count
            let content = line.dropFirst(relativeIndent)
            let omitBase = omitFirstLineBaseIndent && firstEmitted
            firstEmitted = false
            let base = omitBase ? "" : baseIndent
            return base + String(repeating: " ", count: relativeIndent) + content
        }.joined(separator: "\n")
    }

    static func consumedBlockItemCount(plan: KoControlFlowPlan) -> Int {
        switch (plan.site.construct, plan.patternID) {
        case (.guardStmt(_, let tail, _), .gd02), (.guardStmt(_, let tail, _), .gd04):
            return 1 + tail.count
        default:
            return 1
        }
    }

    static func sentinelCount(pattern: KoControlFlowPatternID, site: KoControlFlowSite) -> Int {
        switch pattern {
        case .gd01, .gd03:
            return 2
        case .fs02:
            // FS02 用 if/else 写入 hit/skip 哨兵再 switch：
            // - 单分支必须 2 个不同哨兵，否则 then/else 同值 → 条件为假仍执行业务体
            // - 多分支且无 else 时会追加 skip else，也需要额外独立哨兵
            let n = site.branches.count
            let needsSkipArm = !site.branches.contains(where: { $0.conditionText == nil })
            if n <= 1 { return 2 }
            return needsSkipArm ? n + 1 : n
        default:
            return site.branches.count
        }
    }

    private static func generateLines(
        plan: KoControlFlowPlan,
        carrierLookupSource: String? = nil
    ) -> [String] {
        CarrierLookupContext.source = carrierLookupSource
        defer { CarrierLookupContext.source = nil }
        switch plan.patternID {
        case .fs01:
            return generateFS01(plan: plan)
        case .fs02:
            return generateFS02(plan: plan)
        case .fs03:
            return generateFS03(plan: plan)
        case .fs04:
            return generateFS04(plan: plan)
        case .fs05:
            return generateFS05(plan: plan)
        case .fs06:
            return generateFS06(plan: plan)
        case .fs07:
            return generateFS07(plan: plan)
        case .fs08:
            return generateFS08(plan: plan)
        case .fs09:
            return generateFS09(plan: plan)
        case .fs10:
            return generateFS10(plan: plan)
        case .fs11:
            return generateFS11(plan: plan)
        case .fs12:
            return generateFS12(plan: plan)
        case .fs13:
            return generateFS13(plan: plan)
        case .fs14:
            return generateFS14(plan: plan)
        case .fs15:
            return generateFS15(plan: plan)
        case .fs16:
            return generateFS16(plan: plan)
        case .fs17:
            return generateFS17(plan: plan)
        case .fs18:
            return generateFS18(plan: plan)
        case .fs19:
            return generateFS19(plan: plan)
        case .gd01:
            return generateGD01(plan: plan)
        case .gd02:
            return generateGD02(plan: plan)
        case .gd03:
            return generateGD03(plan: plan)
        case .gd04:
            return generateGD04(plan: plan)
        case .sw01:
            return generateSW01(plan: plan)
        case .sw02:
            return generateSW02(plan: plan)
        }
    }

    // MARK: - FS01: var String + if assign + switch

    private static func generateFS01(plan: KoControlFlowPlan) -> [String] {
        guard let branch = plan.site.branches.first,
              let cond = branch.conditionText,
              let sentinel = plan.sentinels.first
        else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        lines.append(c.declareVar())
        lines.append(contentsOf: ifAssignLines(cond: cond, assign: c.activateAssign(sentinel: sentinel, at: 0)))
        lines.append("switch \(c.name) {")
        lines.append("case \(c.switchCaseLabel(sentinel: sentinel, at: 0)):")
        lines.append(contentsOf: switchCaseBodyLines(branch.bodySource))
        lines.append(contentsOf: switchDefaultLines(for: [branch], returnTypeText: plan.site.returnTypeText))
        lines.append("}")
        return lines
    }

    // MARK: - FS02: let String + if/else sentinel

    private static func generateFS02(plan: KoControlFlowPlan) -> [String] {
        if plan.site.branches.count == 1 {
            guard let branch = plan.site.branches.first,
                  let cond = branch.conditionText,
                  let hit = plan.sentinels.first
            else { return [] }
            let skip: String = {
                if plan.sentinels.count >= 2, plan.sentinels[1] != hit {
                    return plan.sentinels[1]
                }
                return hit == "__skip" ? "__miss" : "__skip"
            }()
            var lines: [String] = []
            let c = plan.carrier
            lines.append(c.declareVar(useLet: c.kind == .string))
            lines.append(contentsOf: ifElseAssignLines(
                cond: cond,
                ifAssign: c.activateAssign(sentinel: hit, at: 0),
                elseAssign: c.deactivateAssign(sentinel: skip, at: 1)
            ))
            lines.append("switch \(c.name) {")
            lines.append("case \(c.switchCaseLabel(sentinel: hit, at: 0)):")
            lines.append(contentsOf: switchCaseBodyLines(branch.bodySource))
            lines.append(contentsOf: switchDefaultLines(for: [branch], returnTypeText: plan.site.returnTypeText))
            lines.append("}")
            return lines
        }
        let skip: String = {
            if plan.sentinels.count > plan.site.branches.count {
                return plan.sentinels[plan.site.branches.count]
            }
            let last = plan.sentinels.last ?? "__skip"
            return last == "__skip" ? "__miss" : "__skip"
        }()
        return generateFS07(plan: plan, useLet: true, skipSentinel: skip)
    }

    // MARK: - FS03: String state + switch（禁止局部 enum）

    private static func generateFS03(plan: KoControlFlowPlan) -> [String] {
        guard let branch = plan.site.branches.first,
              let cond = branch.conditionText,
              let sentinel = plan.sentinels.first
        else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        lines.append(c.declareVar())
        lines.append(contentsOf: ifAssignLines(cond: cond, assign: c.activateAssign(sentinel: sentinel, at: 0)))
        lines.append("switch \(c.name) {")
        lines.append("case \(c.switchCaseLabel(sentinel: sentinel, at: 0)):")
        lines.append(contentsOf: switchCaseBodyLines(branch.bodySource))
        lines.append(contentsOf: switchDefaultLines(for: [branch], returnTypeText: plan.site.returnTypeText))
        lines.append("}")
        return lines
    }

    // MARK: - FS04: Int code

    private static func generateFS04(plan: KoControlFlowPlan) -> [String] {
        guard let branch = plan.site.branches.first,
              let cond = branch.conditionText,
              let sentinel = plan.sentinels.first
        else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        lines.append(c.declareVar())
        lines.append(contentsOf: ifAssignLines(cond: cond, assign: c.activateAssign(sentinel: sentinel, at: 0)))
        lines.append("switch \(c.name) {")
        lines.append("case \(c.switchCaseLabel(sentinel: sentinel, at: 0)):")
        lines.append(contentsOf: switchCaseBodyLines(branch.bodySource))
        lines.append(contentsOf: switchDefaultLines(for: [branch], returnTypeText: plan.site.returnTypeText))
        lines.append("}")
        return lines
    }

    // MARK: - FS05: Optional String + if let + inner switch

    private static func generateFS05(plan: KoControlFlowPlan) -> [String] {
        guard let branch = plan.site.branches.first,
              let cond = branch.conditionText,
              let sentinel = plan.sentinels.first
        else { return [] }

        var lines: [String] = []
        let c = plan.carrier
        lines.append(c.declareOptionalVar())
        lines.append(contentsOf: ifAssignLines(cond: cond, assign: c.activateAssign(sentinel: sentinel, at: 0)))
        lines.append("if let \(c.name) {")
        lines.append("    switch \(c.name) {")
        lines.append("    case \"\(sentinel)\":")
        lines.append(contentsOf: switchCaseBodyLines(branch.bodySource, extra: "    "))
        lines.append("    default:")
        lines.append("        break")
        lines.append("    }")
        lines.append("}")
        return lines
    }

    // MARK: - FS06: [String] pending + for

    private static func generateFS06(plan: KoControlFlowPlan) -> [String] {
        guard let branch = plan.site.branches.first,
              let cond = branch.conditionText,
              let sentinel = plan.sentinels.first
        else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        lines.append(c.declareVar())
        lines.append(contentsOf: ifAssignLines(cond: cond, assign: c.activateAssign(sentinel: sentinel, at: 0)))
        lines.append("for \(c.forLoopItemName) in \(c.name) {")
        lines.append("    switch \(c.forLoopItemName) {")
        lines.append("    case \"\(sentinel)\":")
        lines.append(contentsOf: switchCaseBodyLines(branch.bodySource, extra: "    "))
        lines.append("    default:")
        lines.append("        break")
        lines.append("    }")
        lines.append("}")
        return lines
    }

    // MARK: - FS07: multi-branch key + switch

    private static func generateFS07(plan: KoControlFlowPlan, useLet: Bool = false, skipSentinel: String = "__skip") -> [String] {
        let branches = plan.site.branches
        guard branches.count >= 2 else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        if useLet {
            lines.append(c.declareVar(useLet: c.kind == .string))
        } else {
            lines.append(c.declareVar())
        }

        var endsWithOpenBranch = false
        for (index, branch) in branches.enumerated() {
            let sentinel = plan.sentinels[index]
            if let cond = branch.conditionText {
                let assign = c.activateAssign(sentinel: sentinel, at: index)
                if index == 0 {
                    lines.append(contentsOf: openIfAssignLines(cond: cond, assign: assign))
                } else {
                    lines.append(contentsOf: elseIfAssignLines(cond: cond, assign: assign))
                }
                endsWithOpenBranch = true
            } else {
                lines.append(contentsOf: elseAssignLines(assign: c.activateAssign(sentinel: sentinel, at: index)))
                endsWithOpenBranch = false
            }
        }

        let willAppendSkipElse = useLet && !branches.contains(where: { $0.conditionText == nil })
        if willAppendSkipElse {
            lines.append(contentsOf: elseAssignLines(
                assign: c.deactivateAssign(sentinel: skipSentinel, at: branches.count)
            ))
        } else if endsWithOpenBranch {
            lines.append(contentsOf: closeBranchLines())
        }

        lines.append("switch \(c.name) {")
        for (index, branch) in branches.enumerated() {
            let sentinel = plan.sentinels[index]
            lines.append("case \(c.switchCaseLabel(sentinel: sentinel, at: index)):")
            lines.append(contentsOf: switchCaseBodyLines(branch.bodySource))
        }
        lines.append(contentsOf: switchDefaultLines(for: branches, returnTypeText: plan.site.returnTypeText))
        lines.append("}")
        return lines
    }

    // MARK: - FS08: bitmask

    private static func generateFS08(plan: KoControlFlowPlan) -> [String] {
        let branches = plan.site.branches
        guard branches.count >= 2, branches.count <= 8 else { return generateFS07(plan: plan) }

        var lines: [String] = []
        lines.append("var \(plan.flagName): UInt8 = 0")
        var endsWithOpenBranch = false
        for (index, branch) in branches.enumerated() {
            let bit = 1 << index
            if let cond = branch.conditionText {
                let assign = "\(plan.flagName) |= \(bit)"
                if index == 0 {
                    lines.append(contentsOf: openIfAssignLines(cond: cond, assign: assign))
                } else {
                    lines.append(contentsOf: elseIfAssignLines(cond: cond, assign: assign))
                }
                endsWithOpenBranch = true
            } else {
                lines.append(contentsOf: elseAssignLines(assign: "\(plan.flagName) |= \(bit)"))
                endsWithOpenBranch = false
            }
        }
        if endsWithOpenBranch {
            lines.append(contentsOf: closeBranchLines())
        }

        lines.append("switch \(plan.flagName) {")
        for (index, branch) in branches.enumerated() {
            let bit = 1 << index
            lines.append("case \(bit):")
            lines.append(contentsOf: switchCaseBodyLines(branch.bodySource))
        }
        lines.append(contentsOf: switchDefaultLines(for: branches, returnTypeText: plan.site.returnTypeText))
        lines.append("}")
        return lines
    }

    // MARK: - FS09: path string

    private static func generateFS09(plan: KoControlFlowPlan) -> [String] {
        let branches = plan.site.branches
        guard !branches.isEmpty else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        switch c.kind {
        case .string:
            lines.append("var \(c.name) = \"none\"")
        default:
            lines.append(c.declareVar())
        }
        var endsWithOpenBranch = false
        for (index, branch) in branches.enumerated() {
            let path = "p\(index)"
            if let cond = branch.conditionText {
                let assign = c.activateAssign(sentinel: path, at: index)
                if index == 0 {
                    lines.append(contentsOf: openIfAssignLines(cond: cond, assign: assign))
                } else {
                    lines.append(contentsOf: elseIfAssignLines(cond: cond, assign: assign))
                }
                endsWithOpenBranch = true
            } else {
                lines.append(contentsOf: elseAssignLines(assign: c.activateAssign(sentinel: path, at: index)))
                endsWithOpenBranch = false
            }
        }
        if endsWithOpenBranch {
            lines.append(contentsOf: closeBranchLines())
        }

        lines.append("switch \(c.name) {")
        for (index, branch) in branches.enumerated() {
            let path = "p\(index)"
            lines.append("case \(c.switchCaseLabel(sentinel: path, at: index)):")
            lines.append(contentsOf: switchCaseBodyLines(branch.bodySource))
        }
        lines.append(contentsOf: switchDefaultLines(for: branches, returnTypeText: plan.site.returnTypeText))
        lines.append("}")
        return lines
    }

    // MARK: - FS10: tuple switch (2 branches)

    private static func generateFS10(plan: KoControlFlowPlan) -> [String] {
        let branches = plan.site.branches
        guard branches.count == 2 else { return generateFS07(plan: plan) }

        var lines: [String] = []
        lines.append("var \(plan.flagName)_t1 = \"\"")
        lines.append("var \(plan.flagName)_t2 = \"\"")
        if let cond0 = branches[0].conditionText {
            let assign0 = "\(plan.flagName)_t1 = \"yes\""
            if branches[1].conditionText == nil {
                lines.append(contentsOf: ifAssignLines(cond: cond0, assign: assign0))
            } else {
                lines.append(contentsOf: openIfAssignLines(cond: cond0, assign: assign0))
            }
        }
        if branches[1].conditionText == nil {
            lines.append(contentsOf: ifAssignLines(
                cond: "\(plan.flagName)_t1.isEmpty",
                assign: "\(plan.flagName)_t2 = \"else\""
            ))
        } else if let cond1 = branches[1].conditionText {
            lines.append(contentsOf: elseIfAssignLines(cond: cond1, assign: "\(plan.flagName)_t2 = \"yes\""))
            lines.append(contentsOf: closeBranchLines())
        }

        if branches[1].conditionText == nil {
            lines.append("if \(plan.flagName)_t1 == \"yes\" {")
            lines.append(contentsOf: indent(branches[0].bodySource))
            lines.append("} else {")
            lines.append(contentsOf: indent(branches[1].bodySource))
            lines.append("}")
        } else {
            lines.append("if \(plan.flagName)_t1 == \"yes\" {")
            lines.append(contentsOf: indent(branches[0].bodySource))
            lines.append("} else if \(plan.flagName)_t2 == \"yes\" {")
            lines.append(contentsOf: indent(branches[1].bodySource))
            lines.append("}")
        }
        return lines
    }

    // MARK: - FS11: pipe stage

    private static func generateFS11(plan: KoControlFlowPlan) -> [String] {
        guard let branch = plan.site.branches.first,
              let fullCond = branch.conditionText
        else { return [] }

        let parts = KoControlFlowSyntaxAnalysis.splitConditionTexts(fromConditionsText: fullCond)
        guard parts.count >= 2 else { return generateFS01(plan: plan) }

        var lines: [String] = []
        lines.append("var \(plan.flagName) = 0")
        for (index, part) in parts.enumerated() {
            let stage = index + 1
            if index == 0 {
                lines.append(contentsOf: ifAssignLines(cond: part, assign: "\(plan.flagName) = \(stage)"))
            } else {
                lines.append(contentsOf: ifAssignLines(
                    cond: "\(plan.flagName) == \(index), \(part)",
                    assign: "\(plan.flagName) = \(stage)"
                ))
            }
        }
        lines.append("switch \(plan.flagName) {")
        lines.append("case \(parts.count):")
        lines.append(contentsOf: switchCaseBodyLines(branch.bodySource))
        lines.append(contentsOf: switchDefaultLines(for: [branch], returnTypeText: plan.site.returnTypeText))
        lines.append("}")
        return lines
    }

    // MARK: - FS12: switch dispatch（与 FS01 等价，禁止 defer 以保留执行顺序）

    private static func generateFS12(plan: KoControlFlowPlan) -> [String] {
        generateFS01(plan: plan)
    }

    // MARK: - GD01: bool guard, tail 保留在改写之后（switch default 走 else）

    private static func generateGD01(plan: KoControlFlowPlan) -> [String] {
        guard let cond = plan.site.branches.first?.conditionText,
              case .guardStmt(let elseBody, _, _) = plan.site.construct,
              plan.sentinels.count >= 2
        else { return [] }

        let pass = plan.sentinels[0]
        let fail = plan.sentinels[1]
        let c = plan.carrier

        var lines: [String] = []
        lines.append(c.declareVar())
        lines.append(contentsOf: ifElseAssignLines(
            cond: cond,
            ifAssign: c.activateAssign(sentinel: pass, at: 0),
            elseAssign: c.deactivateAssign(sentinel: fail, at: 1)
        ))
        lines.append("switch \(c.name) {")
        lines.append("case \(c.switchCaseLabel(sentinel: pass, at: 0)):")
        lines.append("    break")
        lines.append("default:")
        lines.append(contentsOf: indent(elseBody))
        lines.append("}")
        return lines
    }

    // MARK: - GD02: guard binding, tail 收入成功路径

    private static func generateGD02(plan: KoControlFlowPlan) -> [String] {
        guard let cond = plan.site.branches.first?.conditionText,
              case .guardStmt(let elseBody, let tailSources, _) = plan.site.construct,
              let ok = plan.sentinels.first
        else { return [] }

        if tailSources.contains(where: { KoControlFlowSyntaxAnalysis.statementsContainReturn(inSource: $0) }) {
            return generateGD04(plan: plan)
        }

        let c = plan.carrier
        var lines: [String] = []
        lines.append("if \(cond) {")
        lines.append("    \(c.declareVar())")
        lines.append("    \(c.activateAssign(sentinel: ok, at: 0))")
        lines.append("    switch \(c.name) {")
        lines.append("    case \(c.switchCaseLabel(sentinel: ok, at: 0)):")
        let tailBody = tailSources.joined(separator: "\n")
        lines.append(contentsOf: switchCaseBodyLines(tailBody, extra: "        "))
        lines.append("    default:")
        lines.append("        break")
        lines.append("    }")
        lines.append("} else {")
        lines.append(contentsOf: indent(elseBody, extra: "    "))
        lines.append("}")
        return lines
    }

    // MARK: - SW01: switch → if/else-if key + switch

    private static func generateSW01(plan: KoControlFlowPlan) -> [String] {
        guard case .switchExpr(let subject) = plan.site.construct else { return [] }
        let branches = plan.site.branches
        guard branches.count >= 2, plan.sentinels.count == branches.count else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        lines.append(c.declareVar())
        var nonDefaultEmitted = 0
        var endsWithOpenBranch = false
        for (index, branch) in branches.enumerated() {
            let sentinel = plan.sentinels[index]
            if branch.isDefaultCase {
                lines.append(contentsOf: elseAssignLines(assign: c.activateAssign(sentinel: sentinel, at: index)))
                endsWithOpenBranch = false
            } else if !branch.switchLabels.isEmpty {
                let tests = branch.switchLabels.map { "\(subject) == \"\($0)\"" }.joined(separator: " || ")
                let assign = c.activateAssign(sentinel: sentinel, at: index)
                if nonDefaultEmitted == 0 {
                    lines.append(contentsOf: openIfAssignLines(cond: tests, assign: assign))
                } else {
                    lines.append(contentsOf: elseIfAssignLines(cond: tests, assign: assign))
                }
                nonDefaultEmitted += 1
                endsWithOpenBranch = true
            }
        }
        if endsWithOpenBranch {
            lines.append(contentsOf: closeBranchLines())
        }

        lines.append("switch \(c.name) {")
        for (index, branch) in branches.enumerated() {
            lines.append("case \(c.switchCaseLabel(sentinel: plan.sentinels[index], at: index)):")
            lines.append(contentsOf: switchCaseBodyLines(branch.bodySource))
        }
        lines.append(contentsOf: switchDefaultLines(for: branches, returnTypeText: plan.site.returnTypeText))
        lines.append("}")
        return lines
    }

    // MARK: - FS13: String flag + if compare (no switch)

    private static func generateFS13(plan: KoControlFlowPlan) -> [String] {
        guard let branch = plan.site.branches.first,
              let cond = branch.conditionText,
              let sentinel = plan.sentinels.first
        else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        lines.append(c.declareVar())
        lines.append(contentsOf: ifAssignLines(cond: cond, assign: c.activateAssign(sentinel: sentinel, at: 0)))
        lines.append(contentsOf: dispatchIfCompareChain(
            emitter: c,
            sentinels: [sentinel],
            bodies: [branch.bodySource]
        ))
        return lines
    }

    // MARK: - FS14: Int flag + if compare

    private static func generateFS14(plan: KoControlFlowPlan) -> [String] {
        guard let branch = plan.site.branches.first,
              let cond = branch.conditionText,
              let sentinel = plan.sentinels.first
        else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        lines.append(c.declareVar())
        lines.append(contentsOf: ifAssignLines(cond: cond, assign: c.activateAssign(sentinel: sentinel, at: 0)))
        lines.append("if \(c.dispatchIfCondition(sentinel: sentinel, at: 0)) {")
        lines.append(contentsOf: indent(branch.bodySource))
        lines.append("}")
        return lines
    }

    // MARK: - FS15: Int state + if compare（禁止局部 enum）

    private static func generateFS15(plan: KoControlFlowPlan) -> [String] {
        guard let branch = plan.site.branches.first,
              let cond = branch.conditionText,
              let sentinel = plan.sentinels.first
        else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        lines.append(c.declareVar())
        lines.append(contentsOf: ifAssignLines(cond: cond, assign: c.activateAssign(sentinel: sentinel, at: 0)))
        lines.append("if \(c.dispatchIfCondition(sentinel: sentinel, at: 0)) {")
        lines.append(contentsOf: indent(branch.bodySource))
        lines.append("}")
        return lines
    }

    // MARK: - FS16: bitmask + if bit-test chain

    private static func generateFS16(plan: KoControlFlowPlan) -> [String] {
        let branches = plan.site.branches
        guard branches.count >= 2, branches.count <= 8 else { return generateFS17(plan: plan) }

        var lines: [String] = []
        lines.append("var \(plan.flagName): UInt8 = 0")
        var endsWithOpenBranch = false
        for (index, branch) in branches.enumerated() {
            let bit = 1 << index
            if let cond = branch.conditionText {
                let assign = "\(plan.flagName) |= \(bit)"
                if index == 0 {
                    lines.append(contentsOf: openIfAssignLines(cond: cond, assign: assign))
                } else {
                    lines.append(contentsOf: elseIfAssignLines(cond: cond, assign: assign))
                }
                endsWithOpenBranch = true
            } else {
                lines.append(contentsOf: elseAssignLines(assign: "\(plan.flagName) |= \(bit)"))
                endsWithOpenBranch = false
            }
        }
        if endsWithOpenBranch {
            lines.append(contentsOf: closeBranchLines())
        }
        lines.append(contentsOf: dispatchIfBitTestChain(
            flagExpr: plan.flagName,
            branches: branches,
            finalBranchIsElse: branches.last?.conditionText == nil
        ))
        return lines
    }

    // MARK: - FS17: path key + if/else-if compare

    private static func generateFS17(plan: KoControlFlowPlan) -> [String] {
        let branches = plan.site.branches
        guard !branches.isEmpty else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        switch c.kind {
        case .string:
            lines.append("var \(c.name) = \"none\"")
        default:
            lines.append(c.declareVar())
        }
        var endsWithOpenBranch = false
        for (index, branch) in branches.enumerated() {
            let path = "p\(index)"
            if let cond = branch.conditionText {
                let assign = c.activateAssign(sentinel: path, at: index)
                if index == 0 {
                    lines.append(contentsOf: openIfAssignLines(cond: cond, assign: assign))
                } else {
                    lines.append(contentsOf: elseIfAssignLines(cond: cond, assign: assign))
                }
                endsWithOpenBranch = true
            } else {
                lines.append(contentsOf: elseAssignLines(assign: c.activateAssign(sentinel: path, at: index)))
                endsWithOpenBranch = false
            }
        }
        if endsWithOpenBranch {
            lines.append(contentsOf: closeBranchLines())
        }
        let sentinels = (0..<branches.count).map { "p\($0)" }
        lines.append(contentsOf: dispatchIfCompareChain(
            emitter: c,
            sentinels: sentinels,
            bodies: branches.map(\.bodySource),
            finalBranchIsElse: branches.last?.conditionText == nil
        ))
        return lines
    }

    // MARK: - FS18: Optional + if let compare

    private static func generateFS18(plan: KoControlFlowPlan) -> [String] {
        guard let branch = plan.site.branches.first,
              let cond = branch.conditionText,
              let sentinel = plan.sentinels.first
        else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        lines.append(c.declareOptionalVar())
        lines.append(contentsOf: ifAssignLines(cond: cond, assign: c.activateAssign(sentinel: sentinel, at: 0)))
        lines.append("if let \(c.name), \(c.dispatchIfCondition(sentinel: sentinel, at: 0)) {")
        lines.append(contentsOf: indent(branch.bodySource))
        lines.append("}")
        return lines
    }

    // MARK: - FS19: if compare dispatch（与 FS13 等价，禁止 defer 以保留执行顺序）

    private static func generateFS19(plan: KoControlFlowPlan) -> [String] {
        generateFS13(plan: plan)
    }

    // MARK: - GD03: guard compare dispatch

    private static func generateGD03(plan: KoControlFlowPlan) -> [String] {
        guard let cond = plan.site.branches.first?.conditionText,
              case .guardStmt(let elseBody, _, _) = plan.site.construct,
              plan.sentinels.count >= 2
        else { return [] }

        let pass = plan.sentinels[0]
        let fail = plan.sentinels[1]
        let c = plan.carrier

        var lines: [String] = []
        lines.append(c.declareVar())
        lines.append(contentsOf: ifElseAssignLines(
            cond: cond,
            ifAssign: c.activateAssign(sentinel: pass, at: 0),
            elseAssign: c.deactivateAssign(sentinel: fail, at: 1)
        ))
        lines.append("guard \(c.dispatchIfCondition(sentinel: pass, at: 0)) else {")
        lines.append(contentsOf: indent(elseBody))
        lines.append("}")
        return lines
    }

    // MARK: - GD04: plain if-else (no flag, no switch)

    private static func generateGD04(plan: KoControlFlowPlan) -> [String] {
        guard let cond = plan.site.branches.first?.conditionText,
              case .guardStmt(let elseBody, let tailSources, _) = plan.site.construct
        else { return [] }

        var lines: [String] = []
        lines.append("if \(cond) {")
        for tail in tailSources {
            lines.append(contentsOf: indent(tail, extra: "    "))
        }
        lines.append("} else {")
        lines.append(contentsOf: indent(elseBody, extra: "    "))
        lines.append("}")
        return lines
    }

    // MARK: - SW02: switch → if key + if compare dispatch

    private static func generateSW02(plan: KoControlFlowPlan) -> [String] {
        guard case .switchExpr(let subject) = plan.site.construct else { return [] }
        let branches = plan.site.branches
        guard branches.count >= 2, plan.sentinels.count == branches.count else { return [] }

        let c = plan.carrier
        var lines: [String] = []
        lines.append(c.declareVar())
        var nonDefaultEmitted = 0
        var endsWithOpenBranch = false
        for (index, branch) in branches.enumerated() {
            let sentinel = plan.sentinels[index]
            if branch.isDefaultCase {
                lines.append(contentsOf: elseAssignLines(assign: c.activateAssign(sentinel: sentinel, at: index)))
                endsWithOpenBranch = false
            } else if !branch.switchLabels.isEmpty {
                let tests = branch.switchLabels.map { "\(subject) == \"\($0)\"" }.joined(separator: " || ")
                let assign = c.activateAssign(sentinel: sentinel, at: index)
                if nonDefaultEmitted == 0 {
                    lines.append(contentsOf: openIfAssignLines(cond: tests, assign: assign))
                } else {
                    lines.append(contentsOf: elseIfAssignLines(cond: tests, assign: assign))
                }
                nonDefaultEmitted += 1
                endsWithOpenBranch = true
            }
        }
        if endsWithOpenBranch {
            lines.append(contentsOf: closeBranchLines())
        }
        lines.append(contentsOf: dispatchIfCompareChain(
            emitter: c,
            sentinels: plan.sentinels,
            bodies: branches.map { normalizeSwitchCaseBodyForIfDispatch($0.bodySource) },
            finalBranchIsElse: branches.last?.isDefaultCase == true
                || branches.last?.conditionText == nil
        ))
        return lines
    }

    /// switch 的 `break` / 空 case 转为 if 分发时视为空体。
    private static func normalizeSwitchCaseBodyForIfDispatch(_ source: String) -> String {
        let trimmed = source.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty || trimmed == "break" { return "" }
        return source
    }

    // MARK: - Helpers

    private static func openIfAssignLines(cond: String, assign: String) -> [String] {
        [
            "if \(cond) {",
            "    \(assign)",
        ]
    }

    private static func ifAssignLines(cond: String, assign: String) -> [String] {
        openIfAssignLines(cond: cond, assign: assign) + ["}"]
    }

    private static func ifElseAssignLines(cond: String, ifAssign: String, elseAssign: String) -> [String] {
        openIfAssignLines(cond: cond, assign: ifAssign)
            + elseAssignLines(assign: elseAssign)
    }

    private static func elseIfAssignLines(cond: String, assign: String) -> [String] {
        [
            "} else if \(cond) {",
            "    \(assign)",
        ]
    }

    private static func elseAssignLines(assign: String) -> [String] {
        [
            "} else {",
            "    \(assign)",
            "}",
        ]
    }

    private static func closeBranchLines() -> [String] { ["}"] }

    private static func dispatchIfCompareChain(
        emitter: KoControlFlowCarrierEmitter,
        sentinels: [String],
        bodies: [String],
        finalBranchIsElse: Bool = false
    ) -> [String] {
        guard sentinels.count == bodies.count, !sentinels.isEmpty else { return [] }
        var lines: [String] = []
        for (index, sentinel) in sentinels.enumerated() {
            let isLast = index == sentinels.count - 1
            if isLast && finalBranchIsElse {
                lines.append("} else {")
            } else if index == 0 {
                lines.append("if \(emitter.dispatchIfCondition(sentinel: sentinel, at: index)) {")
            } else {
                lines.append("} else if \(emitter.dispatchIfCondition(sentinel: sentinel, at: index)) {")
            }
            let body = bodies[index]
            if !body.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                lines.append(contentsOf: indent(body))
            }
        }
        lines.append("}")
        return lines
    }

    private static func dispatchIfBitTestChain(
        flagExpr: String,
        branches: [KoControlFlowBranch],
        finalBranchIsElse: Bool = false
    ) -> [String] {
        guard !branches.isEmpty else { return [] }
        var lines: [String] = []
        for (index, branch) in branches.enumerated() {
            let bit = 1 << index
            let isLast = index == branches.count - 1
            if isLast && finalBranchIsElse {
                lines.append("} else {")
            } else if index == 0 {
                lines.append("if \(flagExpr) & \(bit) != 0 {")
            } else {
                lines.append("} else if \(flagExpr) & \(bit) != 0 {")
            }
            lines.append(contentsOf: indent(branch.bodySource))
        }
        lines.append("}")
        return lines
    }

    private static func switchCaseBodyLines(_ source: String, extra: String = "    ") -> [String] {
        let lines = indent(source, extra: extra)
        if lines.isEmpty {
            return ["\(extra)break"]
        }
        return lines
    }

    private static func indent(_ source: String, extra: String = "    ") -> [String] {
        source
            .components(separatedBy: "\n")
            .map { line in
                let t = line.trimmingCharacters(in: .whitespaces)
                return t.isEmpty ? "" : "\(extra)\(t)"
            }
            .filter { !$0.isEmpty }
    }
}
