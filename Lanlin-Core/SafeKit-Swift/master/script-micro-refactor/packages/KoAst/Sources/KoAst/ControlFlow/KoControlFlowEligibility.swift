import SwiftSyntax

enum KoControlFlowEligibility {
    /// 闭包 / 嵌套 if 深度上限（不含方法体顶层 depth=0）。
    static let maxSiteDepth = 5

    static func isEligibleSite(_ site: KoControlFlowSite, config: KoControlFlowTransformConfig) -> Bool {
        guard !site.methodName.hasPrefix("ko_objc_") else { return false }
        guard site.depth <= maxSiteDepth else { return false }
        guard !site.branches.isEmpty else { return false }

        for branch in site.branches {
            if let cond = branch.conditionText,
               let conditions = KoControlFlowSyntaxAnalysis.parseConditionList(cond),
               KoControlFlowSyntaxAnalysis.conditionsRequireExclusion(conditions)
            {
                return false
            }
        }

        if site.branches.contains(where: { KoControlFlowSyntaxAnalysis.containsKoSplitMarker(inBodySource: $0.bodySource) }) {
            return false
        }
        if site.branches.contains(where: { KoControlFlowSyntaxAnalysis.containsDispatchQueueOrTask(inBodySource: $0.bodySource) }) {
            return false
        }

        switch site.construct {
        case .ifChain:
            if KoControlFlowSyntaxAnalysis.branchesAssignToOuterIdentifier(site.branches) { return false }
            if KoControlFlowIfAnalysis.losesBindingScope(branches: site.branches) { return false }
            for branch in site.branches {
                if branch.bodyLineCount > config.maxElseBodyLines { return false }
                if KoControlFlowSafety.isTransformedSource(branch.bodySource) { return false }
            }
            return true
        case .guardStmt(_, let tailSources, _):
            for branch in site.branches where branch.bodyLineCount > config.maxElseBodyLines {
                return false
            }
            if tailSources.contains(where: { KoControlFlowSafety.isTransformedSource($0) }) { return false }
            if case .guardBinding = site.kind {
                if !config.allowGuardBindings { return false }
                let totalLines = tailSources.joined(separator: "\n")
                    .components(separatedBy: "\n")
                    .filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }
                    .count
                if totalLines > config.maxElseBodyLines { return false }
            }
            return true
        case .switchExpr:
            let caseCount = site.branches.filter { !$0.isDefaultCase }.count
            guard caseCount >= 2, caseCount <= config.maxSwitchCases else { return false }
            for branch in site.branches {
                if branch.bodyLineCount > config.maxElseBodyLines { return false }
                if KoControlFlowSafety.isTransformedSource(branch.bodySource) { return false }
            }
            return true
        }
    }

    static func pattern(
        _ pattern: KoControlFlowPatternID,
        canApplyTo site: KoControlFlowSite,
        config: KoControlFlowTransformConfig
    ) -> Bool {
        switch pattern {
        case .fs01, .fs04, .fs05, .fs06, .fs12:
            return site.construct == .ifChain && site.kind == .simpleIf && allowsSwitchDispatch(site)
        case .fs02:
            return site.construct == .ifChain && (site.kind == .simpleIf || site.kind == .ifElse)
                && allowsSwitchDispatch(site)
        case .fs03:
            return site.construct == .ifChain && site.kind == .simpleIf && site.branches.count == 1
                && allowsSwitchDispatch(site)
        case .fs07, .fs08, .fs09:
            return site.construct == .ifChain && site.branches.count >= 2 && allowsSwitchDispatch(site)
        case .fs10:
            return site.construct == .ifChain && site.branches.count == 2 && allowsSwitchDispatch(site)
        case .fs11:
            guard site.construct == .ifChain,
                  site.branches.count == 1,
                  let cond = site.branches.first?.conditionText,
                  let list = KoControlFlowSyntaxAnalysis.parseConditionList(cond)
            else { return false }
            return site.conditionCount >= 2
                && !KoControlFlowSyntaxAnalysis.losesPipeStageBindingScope(list)
                && allowsSwitchDispatch(site)
        case .fs13, .fs14, .fs15, .fs18, .fs19:
            return site.construct == .ifChain && site.kind == .simpleIf
                && !KoControlFlowSyntaxAnalysis.branchesAssignToOuterIdentifier(site.branches)
                && !isBareIdentifierCondition(site)
        case .fs16, .fs17:
            return site.construct == .ifChain && site.branches.count >= 2
                && !KoControlFlowSyntaxAnalysis.branchesAssignToOuterIdentifier(site.branches)
        case .gd01:
            guard guardBoolWithSimpleElse(site) else { return false }
            if case .guardStmt(let elseBody, _, _) = site.construct,
               KoControlFlowSyntaxAnalysis.statementsContainLoopControl(inSource: elseBody)
            {
                return false
            }
            return true
        case .gd02:
            return site.construct.isGuard && site.kind == .guardBinding && config.allowGuardBindings
        case .gd03:
            return guardBoolWithSimpleElse(site)
        case .gd04:
            return site.construct.isGuard
                && (site.kind == .guardBool
                    || (site.kind == .guardBinding && config.allowGuardBindings))
        case .sw01:
            return site.construct.isSwitch && site.kind == .switchStmt
        case .sw02:
            return site.construct.isSwitch && site.kind == .switchStmt
        }
    }

    /// `if matched {` 等单标识符条件：常与上文 `let matched: Bool` + if/else 赋值配合，改写会破坏 definite initialization。
    private static func isBareIdentifierCondition(_ site: KoControlFlowSite) -> Bool {
        guard site.construct == .ifChain,
              site.branches.count == 1,
              let cond = site.branches.first?.conditionText?
                .trimmingCharacters(in: .whitespacesAndNewlines),
              !cond.isEmpty
        else { return false }
        return cond.range(of: #"^[A-Za-z_]\w*$"#, options: .regularExpression) != nil
    }

    private static func guardBoolWithSimpleElse(_ site: KoControlFlowSite) -> Bool {
        guard site.construct.isGuard,
              site.kind == .guardBool,
              case .guardStmt(let elseBody, _, _) = site.construct
        else { return false }
        return KoControlFlowGuardAnalysis.isSimpleElseBody(elseBody)
    }

    /// `switch` + `default: break` 分发时，含 `return` 的 body 会在 switch 后丢失返回路径；
    /// 含 `break` / `continue` 的 body 只能跳出 switch，无法跳出外层循环。
    private static func allowsSwitchDispatch(_ site: KoControlFlowSite) -> Bool {
        guard site.construct == .ifChain else { return true }
        if KoControlFlowSyntaxAnalysis.branchesAssignToOuterIdentifier(site.branches) {
            return false
        }
        return !site.branches.contains {
            KoControlFlowSyntaxAnalysis.statementsContainReturn(inSource: $0.bodySource)
                || KoControlFlowSyntaxAnalysis.statementsContainLoopControl(inSource: $0.bodySource)
        }
    }
}

private extension KoControlFlowConstruct {
    var isGuard: Bool {
        if case .guardStmt = self { return true }
        return false
    }

    var isSwitch: Bool {
        if case .switchExpr = self { return true }
        return false
    }
}
