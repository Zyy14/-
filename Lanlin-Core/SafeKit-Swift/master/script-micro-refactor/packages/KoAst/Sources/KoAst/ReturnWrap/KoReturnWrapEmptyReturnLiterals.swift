import Foundation

/// 原方法空返回（裸 `return` / `return nil` / 隐式结束）处补全的返回值字面量。
enum KoReturnWrapEmptyReturnLiterals {
  /// 为已确定的返回类型生成随机字面量（每个空返回点独立调用）。
  static func literal(for typeText: String, rng: inout KoSeededRNG) -> String {
    if KoReturnWrapTypeAnalysis.isOptionalType(typeText) {
      let stripped = KoReturnWrapTypeAnalysis.optionalStrippedType(typeText)
      if let kind = KoBasicParamType(typeText: stripped) {
        if rng.chance(45) {
          return KoReturnWrapTypeAnalysis.typedNilLiteral(for: typeText)
        }
        return kind.callLiteral(rng: &rng)
      }
      if let objectExpr = objectExpression(for: stripped, rng: &rng) {
        if rng.chance(45) {
          return KoReturnWrapTypeAnalysis.typedNilLiteral(for: typeText)
        }
        return objectExpr
      }
      return KoReturnWrapTypeAnalysis.typedNilLiteral(for: typeText)
    }
    if let kind = KoBasicParamType(typeText: typeText) {
      return kind.callLiteral(rng: &rng)
    }
    if let objectExpr = objectExpression(for: typeText, rng: &rng) {
      return objectExpr
    }
    return KoReturnWrapLiteralFactory.propertyDefaultLiteral(typeText: typeText, carrierLookupSource: nil)
  }

  private static func objectExpression(for typeName: String, rng: inout KoSeededRNG) -> String? {
    switch typeName {
    case "UIView":
      return "UIView()"
    case "UIViewController":
      return "UIViewController()"
    case "Data":
      return "Data(count: \(rng.nextInt(upperBound: 8) + 1))"
    case "URL":
      let suffix = String(format: "%02X", rng.nextInt(upperBound: 0x100))
      return "URL(string: \"https://example.com/\(suffix)\")!"
    case "KoKernel":
      return "KoKernel()"
    case "KoResponseModel":
      return "KoResponseModel()"
    default:
      return nil
    }
  }
}
