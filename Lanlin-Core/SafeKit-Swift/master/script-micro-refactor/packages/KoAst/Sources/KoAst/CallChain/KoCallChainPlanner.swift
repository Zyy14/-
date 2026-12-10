import Foundation

struct KoCallChainPlanner {
  let seed: UInt64
  let config: KoCallChainTransformConfig
  let reservedMethodNames: Set<String>

  func build(from methods: [KoCallChainCollectedMethod]) -> KoCallChainPlannerResult {
    let eligible = methods.filter { KoCallChainEligibility.isEligibleParent($0) }
    var rng = KoSeededRNG(seed: seed)
    let pickCount = pickTotal(from: eligible.count, rng: &rng)
    let picked = Array(rng.shuffled(eligible).prefix(pickCount))

    var usedNames = reservedMethodNames
    var plans: [KoCallChainPlan] = []

    for method in picked {
      guard let plan = makePlan(from: method, usedNames: &usedNames, rng: &rng) else { continue }
      plans.append(plan)
    }

    return KoCallChainPlannerResult(
      eligibleTotal: eligible.count,
      pickedTotal: picked.count,
      plans: plans
    )
  }

  private func pickTotal(from poolSize: Int, rng: inout KoSeededRNG) -> Int {
    guard poolSize > 0 else { return 0 }
    let minP = max(1, (poolSize * config.minSelectPercent + 99) / 100)
    let maxP = max(minP, (poolSize * config.maxSelectPercent) / 100)
    if minP >= maxP { return minP }
    return minP + rng.nextInt(upperBound: maxP - minP + 1)
  }

  private func makePlan(
    from method: KoCallChainCollectedMethod,
    usedNames: inout Set<String>,
    rng: inout KoSeededRNG
  ) -> KoCallChainPlan? {
    let runs = KoCallChainRunFinder.consecutiveRuns(in: method.bodyItems)
      .filter { $0.count >= config.minChainLength }
    guard !runs.isEmpty else { return nil }

    let run = runs[rng.nextInt(upperBound: runs.count)]
    guard let span = pickSpan(
      in: method.bodyItems,
      run: run,
      allEligible: method.bodyItems.allSatisfy(\.isEligibleVoidKoCall),
      rng: &rng
    ) else { return nil }

    let helperName = pickHelperName(parent: method.name, used: &usedNames, rng: &rng)
    let extracted = span.map { method.bodyItems[$0].sourceText }

    return KoCallChainPlan(
      file: method.file,
      extendedType: method.extendedType,
      isStatic: method.isStatic,
      parentMethodName: method.name,
      helperMethodName: helperName,
      statementRange: span,
      extractedStatements: extracted
    )
  }

  private func pickSpan(
    in items: [KoCallChainBodyItem],
    run: Range<Int>,
    allEligible: Bool,
    rng: inout KoSeededRNG
  ) -> Range<Int>? {
    let runLength = run.count
    guard runLength >= config.minChainLength else { return nil }

    let maxLength: Int
    if allEligible {
      maxLength = min(runLength, items.count - 1)
    } else {
      maxLength = runLength
    }
    guard maxLength >= config.minChainLength else { return nil }

    let lengthRange = config.minChainLength...maxLength
    let chosenLength = lengthRange.lowerBound
      + rng.nextInt(upperBound: lengthRange.count)
    let maxStart = run.upperBound - chosenLength
    let start = run.lowerBound + rng.nextInt(upperBound: maxStart - run.lowerBound + 1)
    return start..<(start + chosenLength)
  }

  private func pickHelperName(
    parent: String,
    used: inout Set<String>,
    rng: inout KoSeededRNG
  ) -> String {
    let base = parent + "Seq"
    if !used.contains(base) {
      used.insert(base)
      return base
    }
    for _ in 0..<32 {
      let candidate = base + String(rng.nextInt(upperBound: 900) + 100)
      if !used.contains(candidate) {
        used.insert(candidate)
        return candidate
      }
    }
    let fallback = base + UUID().uuidString.replacingOccurrences(of: "-", with: "").prefix(6)
    let name = String(fallback)
    used.insert(name)
    return name
  }
}
