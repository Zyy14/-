import Foundation

enum KoReturnWrapEligibility {
  static let excludedMethodNames: Set<String> = KoCallSiteSyncExclusions.methodNames

  /// 与 collector / call rewriter 一致：仅 `ko_*`，排除 `ko_objc_*` 与 `*Impl`。
  static func isKoPrefixedMethodName(_ name: String) -> Bool {
    name.hasPrefix("ko_")
      && !name.hasPrefix("ko_objc_")
      && !name.hasSuffix("Impl")
  }

  static func isKoMethodName(_ name: String) -> Bool {
    isKoPrefixedMethodName(name) && !excludedMethodNames.contains(name)
  }

  static func isEligible(_ method: KoReturnWrapCollectedMethod) -> Bool {
    guard KoReturnWrapEligibility.isKoMethodName(method.name) else { return false }
    if method.hasObjcAttribute || method.isOverride { return false }
    return true
  }

  static func canWrapValue(_ method: KoReturnWrapCollectedMethod) -> Bool {
    guard isEligible(method), let type = method.returnTypeText else { return false }
    let trimmed = type.trimmingCharacters(in: .whitespacesAndNewlines)
    if trimmed.isEmpty || trimmed == "Void" { return false }
    if trimmed.contains("->") { return false }
    if trimmed.hasPrefix("@escaping") { return false }
    return true
  }

  static func canFillVoid(_ method: KoReturnWrapCollectedMethod) -> Bool {
    guard isEligible(method) else { return false }
    return method.isVoid
  }
}
