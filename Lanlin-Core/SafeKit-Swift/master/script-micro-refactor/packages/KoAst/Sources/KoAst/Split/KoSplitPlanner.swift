import Foundation

struct KoSplitPlanner {
    let config: KoSplitTransformConfig
    var rng: KoSeededRNG

    init(seed: UInt64, config: KoSplitTransformConfig = KoAstConfig.shared.transformSplit) {
        self.config = config
        self.rng = KoSeededRNG(seed: seed)
    }

    mutating func buildPlans(from blocks: [KoSplitBlock]) -> KoSplitPlanResult {
        let eligible = blocks.filter { $0.codeLineCount > 1 }
        guard !eligible.isEmpty else {
            return KoSplitPlanResult(
                eligibleCount: 0,
                targetCount: 0,
                plans: [],
                closureExtraTemplateSummary: ""
            )
        }

        var templateUsage = KoClosureExtraTemplateUsage(
            maxPerTemplate: config.closureExtraParamUse.maxPerTemplateGroup
        )

        let minCount = max(1, eligible.count * config.minSelectPercent / 100)
        let maxCount = max(
            minCount,
            min(eligible.count, eligible.count * config.maxSelectPercent / 100)
        )
        let targetCount = minCount + rng.nextInt(upperBound: maxCount - minCount + 1)

        let shuffled = rng.shuffled(eligible)
        let selected = Array(shuffled.prefix(targetCount))

        let closureCap = maxClosureSlots(selectedCount: selected.count)
        let closureEligibleIndices = selected.indices.filter { index in
            canUseClosureStyle(selected[index])
        }
        let closureSlots = min(closureCap, closureEligibleIndices.count)
        let closureIndexSet: Set<Int>
        if closureSlots == 0 {
            closureIndexSet = []
        } else {
            let picked = rng.shuffled(Array(closureEligibleIndices)).prefix(closureSlots)
            closureIndexSet = Set(picked)
        }

        let plans = selected.enumerated().map { index, block in
            let useClosure = closureIndexSet.contains(index)
            let style: KoSplitStyle = useClosure ? .closure : .method
            let extra: KoSplitExtraParam?
            let inSig = block.inSignature.trimmingCharacters(in: .whitespaces)
            if style == .closure,
               !inSig.isEmpty,
               rng.chance(config.extraClosureParamProbabilityPercent) {
                extra = makeExtraParam(existing: block, templateUsage: &templateUsage)
            } else {
                extra = nil
            }
            return KoSplitPlan(block: block, style: style, extraClosureParam: extra)
        }

        return KoSplitPlanResult(
            eligibleCount: eligible.count,
            targetCount: targetCount,
            plans: plans,
            closureExtraTemplateSummary: templateUsage.usageSummary
        )
    }

    /// 严格小于 `maxClosurePercent`：例如 40 表示 closure 占比 < 40%
    private func maxClosureSlots(selectedCount: Int) -> Int {
        guard selectedCount > 0 else { return 0 }
        let limit = config.maxClosurePercent
        guard limit > 0 else { return 0 }
        // 最多 floor(n * (limit - 1) / 100)，保证 count/n < limit/100
        return (selectedCount * max(limit - 1, 0)) / 100
    }

    private func canUseClosureStyle(_ block: KoSplitBlock) -> Bool {
        guard block.closureAllowed else { return false }
        guard block.hasTopLevelReturn else { return true }
        let out = block.outSignature.trimmingCharacters(in: .whitespaces)
        return out != "Void" && !out.isEmpty
    }

    private mutating func makeExtraParam(
        existing: KoSplitBlock,
        templateUsage: inout KoClosureExtraTemplateUsage
    ) -> KoSplitExtraParam {
        let used = usedNamesForExtraClosureParam(existing: existing)
        var name = KoParamNamePool.names[rng.nextInt(upperBound: KoParamNamePool.names.count)]
        var attempts = 0
        while used.contains(name), attempts < 64 {
            name = KoParamNamePool.names[rng.nextInt(upperBound: KoParamNamePool.names.count)]
            attempts += 1
        }
        let types = ["Int", "String", "Bool", "CGFloat", "Double"]
        let type = types[rng.nextInt(upperBound: types.count)]
        let defaultValue: String
        switch type {
        case "Int": defaultValue = "0"
        case "String": defaultValue = "\"\""
        case "Bool": defaultValue = "false"
        case "CGFloat", "Double": defaultValue = "0"
        default: defaultValue = "0"
        }

        var useStatements: [String] = []
        let closureName = KoSplitCodegen.closureLocalName(helperName: existing.helperName)
        let bodyLines = existing.bodyText
            .components(separatedBy: "\n")
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty }
        let safeIndices = KoSplitCodegen.safeInsertIndices(for: bodyLines)
        let insertIndex = safeIndices[rng.nextInt(upperBound: safeIndices.count)]

        if let kind = KoBasicParamType(typeText: type),
           !templateUsage.isFullyExhausted,
           templateUsage.hasAvailableTemplate(for: kind),
           rng.chance(config.closureExtraParamUse.insertProbabilityPercent) {
            useStatements = templateUsage.pickLines(
                blockID: existing.id,
                helperName: existing.helperName,
                closureName: closureName,
                type: kind,
                paramName: name,
                rng: &rng
            )
        }
        if useStatements.isEmpty {
            useStatements = KoClosureExtraSideEffectGenerator.fallbackLines(
                closureName: closureName,
                paramName: name,
                typeText: type,
                rng: &rng
            )
        }

        return KoSplitExtraParam(
            name: name,
            typeText: type,
            defaultValue: defaultValue,
            useStatements: useStatements,
            useStatementInsertIndex: insertIndex
        )
    }

    /// 避免 closure 额外形参与 `{ block in` / 方法 inSignature 或块内 `let block` 冲突。
    private func usedNamesForExtraClosureParam(existing: KoSplitBlock) -> Set<String> {
        var used = Set(KoSplitCodegen.parseParameterNames(existing.inSignature))
        let body = existing.bodyText
        let closureCapture = #"\{\s*([A-Za-z_][A-Za-z0-9_]*)\s+in"#
        if let regex = try? NSRegularExpression(pattern: closureCapture) {
            let range = NSRange(body.startIndex..<body.endIndex, in: body)
            for match in regex.matches(in: body, range: range) {
                guard match.numberOfRanges > 1,
                      let cap = Range(match.range(at: 1), in: body)
                else { continue }
                used.insert(String(body[cap]))
            }
        }
        for keyword in ["let ", "var "] {
            var search = body.startIndex
            while search < body.endIndex,
                  let found = body.range(of: keyword, range: search..<body.endIndex)
            {
                let after = found.upperBound
                guard after < body.endIndex else { break }
                var end = after
                while end < body.endIndex, body[end].isLetter || body[end].isNumber || body[end] == "_" {
                    end = body.index(after: end)
                }
                if end > after { used.insert(String(body[after..<end])) }
                search = found.upperBound
            }
        }
        return used
    }
}
