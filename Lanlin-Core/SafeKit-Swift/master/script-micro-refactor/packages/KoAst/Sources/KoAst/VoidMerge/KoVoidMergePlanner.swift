import Foundation

struct KoVoidMergeTransformConfig: Equatable {
  let minSelectPercent: Int
  let maxSelectPercent: Int
  let maxBranchesPerMethod: Int

  static let fallback = KoVoidMergeTransformConfig(
    minSelectPercent: 20,
    maxSelectPercent: 80,
    maxBranchesPerMethod: 3
  )
}

struct KoVoidMergePlanner {
  let seed: UInt64
  let config: KoVoidMergeTransformConfig
  let reservedMethodNames: Set<String>

  init(
    seed: UInt64,
    config: KoVoidMergeTransformConfig,
    reservedMethodNames: Set<String> = []
  ) {
    self.seed = seed
    self.config = config
    self.reservedMethodNames = reservedMethodNames
  }

  func build(from methods: [KoVoidMergeCollectedMethod]) -> KoVoidMergePlannerResult {
    let eligible = methods.filter { KoVoidMergeEligibility.isEligible($0) }
    var rng = KoSeededRNG(seed: seed)
    let pickCount = pickTotal(from: eligible.count, rng: &rng)
    let picked = Array(rng.shuffled(eligible).prefix(pickCount))
    let grouped = Dictionary(grouping: picked) {
      KoVoidMergeContextKey(extendedType: $0.extendedType, isStatic: $0.isStatic)
    }

    var plans: [KoVoidMergePlan] = []
    var usedMethodNames = reservedMethodNames.union(methods.map(\.name))
    for (_, contextMethods) in grouped {
      let shuffled = rng.shuffled(contextMethods)
      var index = 0
      while index < shuffled.count {
        let remaining = shuffled.count - index
        if remaining < 2 { break }
        let groupSize = pickGroupSize(remaining: remaining, rng: &rng)
        let group = Array(shuffled[index..<(index + groupSize)])
        index += groupSize
        if let plan = makePlan(
          from: group,
          usedMethodNames: &usedMethodNames,
          rng: &rng
        ) {
          plans.append(plan)
        }
      }
    }

    let removed = plans.reduce(0) { $0 + $1.branches.count }
    return KoVoidMergePlannerResult(
      eligibleTotal: eligible.count,
      pickedTotal: picked.count,
      mergedGroups: plans.count,
      removedMethods: removed,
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

  private func pickGroupSize(remaining: Int, rng: inout KoSeededRNG) -> Int {
    let cap = min(config.maxBranchesPerMethod, remaining)
    if cap <= 2 { return cap }
    return rng.chance(50) ? 2 : 3
  }

  private func makePlan(
    from group: [KoVoidMergeCollectedMethod],
    usedMethodNames: inout Set<String>,
    rng: inout KoSeededRNG
  ) -> KoVoidMergePlan? {
    guard group.count >= 2 else { return nil }
    guard let anchor = group.first else { return nil }
    let sameContext = group.allSatisfy {
      $0.extendedType == anchor.extendedType && $0.isStatic == anchor.isStatic
    }
    guard sameContext else { return nil }

    var paramKind = KoBasicParamType.allCases[rng.nextInt(upperBound: KoBasicParamType.allCases.count)]
    if paramKind == .bool, group.count > 2 {
      paramKind = .string
    }

    var usedLabels = Set<String>()
    let paramName = KoParamNamePool.pickInternalName(used: &usedLabels, forbidden: [], rng: &rng)
    let mergedMethodName = pickMergedMethodName(used: &usedMethodNames, rng: &rng)

    var usedDiscriminators = Set<String>()
    var branches: [KoVoidMergeBranch] = []
    for (branchIndex, method) in group.enumerated() {
      let literal = pickDiscriminator(
        kind: paramKind,
        branchIndex: branchIndex,
        used: &usedDiscriminators,
        rng: &rng
      )
      branches.append(
        KoVoidMergeBranch(
          originalMethodName: method.name,
          sourceFile: method.file,
          discriminatorLiteral: literal,
          compareLiteral: literal,
          bodyStatements: method.bodyStatements,
          availabilityGuard: KoAvailabilitySupport.inferredAvailabilityGuard(
            bodyText: method.bodyStatements.joined(separator: "\n"),
            availabilityAttributes: method.availabilityAttributes
          )
        )
      )
    }

    return KoVoidMergePlan(
      insertFile: anchor.file,
      extendedType: anchor.extendedType,
      isStatic: anchor.isStatic,
      mergedMethodName: mergedMethodName,
      paramName: paramName,
      paramTypeText: paramKind.typeText,
      dispatchStyle: rng.chance(50) ? .ifElse : .switchExpr,
      branches: branches
    )
  }

  private func pickMergedMethodName(used: inout Set<String>, rng: inout KoSeededRNG) -> String {
    var poolUsed = Set<String>()
    for _ in 0..<120 {
      let word = KoParamNamePool.pickInternalName(used: &poolUsed, forbidden: [], rng: &rng)
      let name = "ko_merge\(word.prefix(1).uppercased())\(word.dropFirst())"
      if !used.contains(name) {
        used.insert(name)
        return name
      }
    }
    for _ in 0..<120 {
      let suffix = String(format: "%04X", rng.nextInt(upperBound: 0x10000))
      let name = "ko_merge\(suffix)"
      if !used.contains(name) {
        used.insert(name)
        return name
      }
    }
    let fallback = "ko_merge\(String(format: "%08X", seed ^ rng.next()))"
    used.insert(fallback)
    return fallback
  }

  private func pickDiscriminator(
    kind: KoBasicParamType,
    branchIndex: Int,
    used: inout Set<String>,
    rng: inout KoSeededRNG
  ) -> String {
    for _ in 0..<40 {
      let candidate: String
      switch kind {
      case .string:
        candidate = "\"\(String(format: "%02X", rng.nextInt(upperBound: 0x100)))\""
      case .int:
        candidate = "\(branchIndex + 1 + rng.nextInt(upperBound: 7))"
      case .uint:
        candidate = "\(branchIndex + 1 + rng.nextInt(upperBound: 7))"
      case .bool:
        candidate = branchIndex == 0 ? "true" : "false"
      case .double:
        candidate = String(format: "%.3f", Double(branchIndex + 1) + Double(rng.nextInt(upperBound: 10)) / 100.0)
      case .cgFloat:
        candidate = String(format: "%.2f", Double(branchIndex + 1) + Double(rng.nextInt(upperBound: 10)) / 10.0)
      }
      if used.insert(candidate).inserted { return candidate }
    }
    return "\"\(branchIndex)\""
  }
}
