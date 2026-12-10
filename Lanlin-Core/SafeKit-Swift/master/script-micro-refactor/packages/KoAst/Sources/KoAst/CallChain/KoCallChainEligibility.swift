import Foundation

enum KoCallChainEligibility {
  static let excludedMethodNames: Set<String> = KoCallSiteSyncExclusions.methodNames

  static func isKoMethodName(_ name: String) -> Bool {
    name.hasPrefix("ko_")
      && !name.hasPrefix("ko_objc_")
      && !name.hasSuffix("Impl")
      && !excludedMethodNames.contains(name)
  }

  static func isKoVoidCallName(_ name: String) -> Bool {
    isKoMethodName(name)
  }

  static func isEligibleParent(_ method: KoCallChainCollectedMethod) -> Bool {
    guard isKoMethodName(method.name) else { return false }
    if method.hasObjcAttribute || method.isOverride { return false }
    guard !method.bodyItems.isEmpty else { return false }
    return KoCallChainRunFinder.consecutiveRuns(in: method.bodyItems).contains { $0.count >= 2 }
  }
}
