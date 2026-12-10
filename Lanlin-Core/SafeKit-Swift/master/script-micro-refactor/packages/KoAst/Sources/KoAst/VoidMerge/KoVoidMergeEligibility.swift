import Foundation

enum KoVoidMergeEligibility {
  static let excludedMethodNames: Set<String> = KoCallSiteSyncExclusions.methodNames

  static func isKoMethodName(_ name: String) -> Bool {
    name.hasPrefix("ko_")
      && !name.hasPrefix("ko_objc_")
      && !name.hasSuffix("Impl")
      && !excludedMethodNames.contains(name)
  }

  static func isEligible(_ method: KoVoidMergeCollectedMethod) -> Bool {
    guard isKoMethodName(method.name) else { return false }
    if method.hasObjcAttribute || method.isOverride { return false }
    guard !method.bodyStatements.isEmpty else { return false }
    return true
  }
}
