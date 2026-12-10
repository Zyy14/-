import Foundation

struct KoReturnWrapTransformConfig: Equatable {
  let minSelectPercent: Int
  let maxSelectPercent: Int
  let valueCollectionWeight: Int
  let valueCarrierWeight: Int

  static let fallback = KoReturnWrapTransformConfig(
    minSelectPercent: 10,
    maxSelectPercent: 60,
    valueCollectionWeight: 70,
    valueCarrierWeight: 30
  )
}

struct KoReturnWrapPlanner {
  let seed: UInt64
  let config: KoReturnWrapTransformConfig

  func build(from methods: [KoReturnWrapCollectedMethod]) -> KoReturnWrapPlannerResult {
    var rng = KoSeededRNG(seed: seed)
    let voidPool = methods.filter { KoReturnWrapEligibility.canFillVoid($0) }
    let valuePool = methods.filter { KoReturnWrapEligibility.canWrapValue($0) }

    let voidPick = pickCount(from: voidPool.count, rng: &rng)
    let valuePick = pickCount(from: valuePool.count, rng: &rng)

    let voidChosen = rng.shuffled(voidPool).prefix(voidPick)
    let valueChosen = rng.shuffled(valuePool).prefix(valuePick)

    var plans: [KoReturnWrapPlan] = []
    var carrierIndex = 0
    var usedCarrierNames = Set<String>()

    for method in voidChosen {
      let typeText = KoReturnWrapVoidTypePool.pickType(rng: &rng)
      let literalSeed = rng.next()
      plans.append(
        KoReturnWrapPlan(
          method: method,
          strategy: .voidToTyped(newReturnType: typeText, literalSeed: literalSeed)
        )
      )
    }

    for method in valueChosen {
      guard let originalType = method.returnTypeText else { continue }
      let useCarrier = rng.nextInt(upperBound: config.valueCollectionWeight + config.valueCarrierWeight)
        >= config.valueCollectionWeight
      if useCarrier {
        let structName = uniqueCarrierStructName(
          methodName: method.name,
          carrierIndex: carrierIndex,
          used: &usedCarrierNames
        )
        carrierIndex += 1
        let extraCount = rng.nextInt(upperBound: 3) + 1
        let propertyBundle = KoReturnWrapLiteralFactory.carrierPropertyBundle(
          extraCount: extraCount,
          rng: &rng
        )
        let wrapSeed = rng.next()
        let isClass = rng.nextInt(upperBound: 2) == 1
        let carrier = KoReturnWrapCarrierPlan(
          structName: structName,
          payloadProperty: propertyBundle.payloadProperty,
          payloadType: originalType,
          extraProperties: propertyBundle.extraProperties,
          isClass: isClass
        )
        plans.append(
          KoReturnWrapPlan(
            method: method,
            strategy: .carrier(
              carrier,
              wrapSeed: wrapSeed,
              access: KoReturnWrapAccess(suffix: ".\(propertyBundle.payloadProperty)")
            )
          )
        )
      } else {
        let kind = pickCollectionKind(rng: &rng, originalType: originalType)
        let extraCount: Int
        switch kind {
        case .set:
          extraCount = 0
        case .array:
          extraCount = rng.nextInt(upperBound: 2) + 1
        default:
          extraCount = rng.nextInt(upperBound: 2) + 1
        }
        let extraSchemas: [KoReturnWrapExtraSchema]
        if kind == .array {
          extraSchemas = KoReturnWrapLiteralFactory.homogeneousExtraSchemas(
            count: extraCount,
            elementType: originalType,
            rng: &rng,
            prefix: "ko_e"
          )
        } else {
          extraSchemas = KoReturnWrapLiteralFactory.extraSchemas(
            count: extraCount,
            rng: &rng,
            prefix: "ko_e"
          )
        }
        let wrapSeed = rng.next()
        let access = KoReturnWrapAccess(
          suffix: KoReturnWrapLiteralFactory.accessSuffix(
            kind: kind,
            originalType: originalType,
            extraSchemas: extraSchemas
          )
        )
        plans.append(
          KoReturnWrapPlan(
            method: method,
            strategy: .collection(
              kind: kind,
              extraSchemas: extraSchemas,
              wrapSeed: wrapSeed,
              access: access
            )
          )
        )
      }
    }

    return KoReturnWrapPlannerResult(
      voidEligible: voidPool.count,
      voidPicked: voidChosen.count,
      valueEligible: valuePool.count,
      valuePicked: valueChosen.count,
      plans: plans
    )
  }

  /// `KoRRet_XXXX` 仅 16 位哈希，需在规划阶段保证全局唯一，避免 regroup 后多文件重复定义。
  private func uniqueCarrierStructName(
    methodName: String,
    carrierIndex: Int,
    used: inout Set<String>
  ) -> String {
    var salt = 0
    while true {
      let name = KoReturnWrapLiteralFactory.carrierStructName(
        methodName: methodName,
        seed: seed,
        index: carrierIndex &+ salt
      )
      if used.insert(name).inserted {
        return name
      }
      salt += 1
    }
  }

  private func pickCount(from poolSize: Int, rng: inout KoSeededRNG) -> Int {
    guard poolSize > 0 else { return 0 }
    let minP = max(1, (poolSize * config.minSelectPercent + 99) / 100)
    let maxP = max(minP, (poolSize * config.maxSelectPercent) / 100)
    if minP >= maxP { return minP }
    return minP + rng.nextInt(upperBound: maxP - minP + 1)
  }

  private func pickCollectionKind(rng: inout KoSeededRNG, originalType: String) -> KoReturnWrapCollectionKind {
    var kinds = KoReturnWrapCollectionKind.allCases
    if KoReturnWrapTypeAnalysis.isOptionalType(originalType) {
      kinds.removeAll { $0 == .set }
    }
    if !KoReturnWrapTypeAnalysis.supportsHomogeneousArrayWrap(originalType) {
      kinds.removeAll { $0 == .array }
    }
    if !KoReturnWrapTypeAnalysis.supportsSetWrap(originalType) {
      kinds.removeAll { $0 == .set }
    }
    return kinds[rng.nextInt(upperBound: kinds.count)]
  }
}
