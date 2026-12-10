import Foundation

enum KoReturnWrapVoidTypePool {
  static let systemOptionals = [
    "UIView?", "UIViewController?", "String?", "Data?", "URL?",
  ]
  static let internalOptionals = [
    "KoKernel?", "KoResponseModel?", "KoWebView?",
  ]

  static func pick(rng: inout KoSeededRNG) -> (typeText: String, literal: String) {
    let typeText = pickType(rng: &rng)
    let literal = literal(for: typeText, rng: &rng)
    return (typeText, literal)
  }

  static func pickType(rng: inout KoSeededRNG) -> String {
    let bucket = rng.nextInt(upperBound: 3)
    switch bucket {
    case 0:
      return KoBasicParamType.allCases[rng.nextInt(upperBound: KoBasicParamType.allCases.count)].typeText
    case 1:
      return systemOptionals[rng.nextInt(upperBound: systemOptionals.count)]
    default:
      return internalOptionals[rng.nextInt(upperBound: internalOptionals.count)]
    }
  }

  /// 为已确定的返回类型生成随机字面量（每个 `return` 点独立调用）。
  static func literal(for typeText: String, rng: inout KoSeededRNG) -> String {
    KoReturnWrapEmptyReturnLiterals.literal(for: typeText, rng: &rng)
  }
}

final class KoReturnWrapVoidLiteralSource {
  private let returnType: String
  private var rng: KoSeededRNG

  init(returnType: String, literalSeed: UInt64) {
    self.returnType = returnType
    self.rng = KoSeededRNG(seed: literalSeed)
  }

  func nextLiteral() -> String {
    KoReturnWrapVoidTypePool.literal(for: returnType, rng: &rng)
  }
}

final class KoReturnWrapExtraLiteralSource {
  private var rng: KoSeededRNG

  init(seed: UInt64) {
    self.rng = KoSeededRNG(seed: seed)
  }

  func slots(from schemas: [KoReturnWrapExtraSchema]) -> [KoReturnWrapExtraSlot] {
    schemas.map { schema in
      let kind = KoBasicParamType(typeText: schema.typeText) ?? .int
      return KoReturnWrapExtraSlot(
        key: schema.key,
        typeText: schema.typeText,
        literal: kind.callLiteral(rng: &rng)
      )
    }
  }

}

enum KoReturnWrapLiteralFactory {
  static func extraSchemas(count: Int, rng: inout KoSeededRNG, prefix: String) -> [KoReturnWrapExtraSchema] {
    guard count > 0 else { return [] }
    var used = Set<String>()
    var result: [KoReturnWrapExtraSchema] = []
    for index in 0..<count {
      var key = "\(prefix)\(index)"
      while used.contains(key) {
        key = "\(prefix)\(index)_\(rng.nextInt(upperBound: 100))"
      }
      used.insert(key)
      let kind = KoBasicParamType.allCases[rng.nextInt(upperBound: KoBasicParamType.allCases.count)]
      result.append(KoReturnWrapExtraSchema(key: key, typeText: kind.typeText))
    }
    return result
  }

  /// 数组包裹的额外元素必须与 payload 同类型。
  static func homogeneousExtraSchemas(
    count: Int,
    elementType: String,
    rng: inout KoSeededRNG,
    prefix: String
  ) -> [KoReturnWrapExtraSchema] {
    guard count > 0 else { return [] }
    let typeText = KoReturnWrapTypeAnalysis.optionalStrippedType(elementType)
    var used = Set<String>()
    var result: [KoReturnWrapExtraSchema] = []
    for index in 0..<count {
      var key = "\(prefix)\(index)"
      while used.contains(key) {
        key = "\(prefix)\(index)_\(rng.nextInt(upperBound: 100))"
      }
      used.insert(key)
      result.append(KoReturnWrapExtraSchema(key: key, typeText: typeText))
    }
    return result
  }

  static func extraSlots(count: Int, rng: inout KoSeededRNG, prefix: String) -> [KoReturnWrapExtraSlot] {
    let schemas = extraSchemas(count: count, rng: &rng, prefix: prefix)
    let source = KoReturnWrapExtraLiteralSource(seed: rng.next())
    return source.slots(from: schemas)
  }

  static func wrapExpression(
    _ expr: String,
    kind: KoReturnWrapCollectionKind,
    originalType: String,
    extras: [KoReturnWrapExtraSlot]
  ) -> String {
    let payload: String
    if KoReturnWrapTypeAnalysis.isNilLiteral(expr) {
      // `return nil` 必须保留语义为 nil；emptyReturnLiteral 会注入随机占位值，破坏 guard 失败路径。
      payload = KoReturnWrapTypeAnalysis.payloadExpression(expr, originalType: originalType)
    } else {
      payload = expr
    }
    switch kind {
    case .array:
      let tail = extras.map(\.literal).joined(separator: ", ")
      return "[\(payload), \(tail)]"
    case .dictionary:
      let payloadExpr = dictionaryAnyPayloadExpression(payload, originalType: originalType)
      var parts = ["\"ko_v0\": \(payloadExpr)"]
      for slot in extras {
        parts.append("\"\(slot.key)\": \(slot.literal)")
      }
      return "[" + parts.joined(separator: ", ") + "]"
    case .tuple:
      let tail = extras.map(\.literal).joined(separator: ", ")
      return "(\(payload), \(tail))"
    case .set:
      if KoReturnWrapTypeAnalysis.isOptionalType(originalType) {
        return "Set<\(originalType)>([\(payload)])"
      }
      return "Set([\(payload)])"
    }
  }

  static func accessSuffix(
    kind: KoReturnWrapCollectionKind,
    originalType: String,
    extraSchemas: [KoReturnWrapExtraSchema]
  ) -> String {
    let optional = KoReturnWrapTypeAnalysis.isOptionalType(originalType)
    switch kind {
    case .array:
      return optional ? ".first.flatMap({ $0 })" : ".first!"
    case .dictionary:
      if optional {
        let castType = KoReturnWrapTypeAnalysis.optionalStrippedType(originalType)
        return "[\"ko_v0\"] as? \(castType)"
      }
      return "[\"ko_v0\"] as! \(originalType)"
    case .tuple:
      return ".0"
    case .set:
      return optional ? ".first.flatMap({ $0 })" : ".first!"
    }
  }

  static func wrappedReturnType(
    kind: KoReturnWrapCollectionKind,
    originalType: String,
    extraSchemas: [KoReturnWrapExtraSchema]
  ) -> String {
    switch kind {
    case .array:
      return "[\(originalType)]"
    case .dictionary:
      return "[String: Any]"
    case .tuple:
      let tail = extraSchemas.map(\.typeText).joined(separator: ", ")
      return "(\(originalType), \(tail))"
    case .set:
      return "Set<\(originalType)>"
    }
  }

  static func carrierStructName(methodName: String, seed: UInt64, index: Int) -> String {
    var hash: UInt64 = 0xCBF2_9CE4_8422_2325
    for byte in methodName.utf8 {
      hash ^= UInt64(byte)
      hash &*= 0x0000_0100_0000_01B3
    }
    let mixed = UInt(truncatingIfNeeded: seed) ^ UInt(truncatingIfNeeded: index) ^ UInt(truncatingIfNeeded: hash)
    return "KoRRet_\(String(format: "%04X", mixed & 0xFFFF))"
  }

  /// carrier 属性名来自词库，禁止 `ko_` 前缀。
  static func carrierPropertyBundle(
    extraCount: Int,
    rng: inout KoSeededRNG
  ) -> (payloadProperty: String, extraProperties: [KoReturnWrapExtraSchema]) {
    var used = Set<String>()
    let payloadProperty = KoParamNamePool.pickInternalName(used: &used, forbidden: [], rng: &rng)
    var extraProperties: [KoReturnWrapExtraSchema] = []
    for _ in 0..<extraCount {
      let key = KoParamNamePool.pickInternalName(used: &used, forbidden: [], rng: &rng)
      let kind = KoBasicParamType.allCases[rng.nextInt(upperBound: KoBasicParamType.allCases.count)]
      extraProperties.append(KoReturnWrapExtraSchema(key: key, typeText: kind.typeText))
    }
    return (payloadProperty, extraProperties)
  }

  /// `[String: Any]` 字典 payload 中 `.zero` 需显式类型（如 `UIEdgeInsets.zero`）。
  static func qualifiedDictionaryPayload(_ payload: String, originalType: String) -> String {
    let trimmed = payload.trimmingCharacters(in: .whitespacesAndNewlines)
    guard trimmed == ".zero" else { return payload }
    let stripped = KoReturnWrapTypeAnalysis.optionalStrippedType(originalType)
    guard let first = stripped.first, first.isUppercase else { return payload }
    return "\(stripped).zero"
  }

  /// `[String: Any]` 存数组 payload 时须物化惰性序列，否则下游 `as! [T]` 运行时崩溃。
  static func materializedDictionaryPayload(_ payload: String, originalType: String) -> String {
    let qualified = qualifiedDictionaryPayload(payload, originalType: originalType)
    guard KoReturnWrapTypeAnalysis.isArrayTypeText(originalType),
          shouldMaterializeLazyPayload(qualified)
    else {
      return qualified
    }
    return "Array(\(qualified))"
  }

  /// `[String: Any]` 无法从裸 `Optional.none` / `Optional.some` 推断 Wrapped。
  /// 可选原类型的 IIFE payload（如 `({ ... return nil })()`）若直接作 dict 值，
  /// 会被推断为 `Any`，导致内部 `return nil` 编译失败。
  static func dictionaryAnyPayloadExpression(_ payload: String, originalType: String) -> String {
    let trimmed = payload.trimmingCharacters(in: .whitespacesAndNewlines)
    if trimmed == "Optional.none" {
      if KoReturnWrapTypeAnalysis.isOptionalType(originalType) {
        return KoReturnWrapTypeAnalysis.typedNilLiteral(for: originalType)
      }
      return "nil as Any"
    }
    if trimmed.hasPrefix("Optional.some("), trimmed.hasSuffix(")") {
      let innerStart = trimmed.index(trimmed.startIndex, offsetBy: "Optional.some(".count)
      let innerEnd = trimmed.index(before: trimmed.endIndex)
      let inner = String(trimmed[innerStart..<innerEnd])
      return "(\(inner) as Any)"
    }
    let materialized = materializedDictionaryPayload(trimmed, originalType: originalType)
    if KoReturnWrapTypeAnalysis.isOptionalType(originalType) {
      // 外层 `as Original?` 给 IIFE 上下文类型，再 `as Any` 塞进字典。
      return "((\(materialized)) as \(originalType)) as Any"
    }
    return materialized
  }

  private static func shouldMaterializeLazyPayload(_ payload: String) -> Bool {
    payload.contains(".lazy")
  }

  /// 额外属性声明默认值（不在 init 形参中传入）。
  static func propertyDefaultLiteral(typeText: String, carrierLookupSource: String? = nil) -> String {
    let trimmed = typeText.trimmingCharacters(in: .whitespacesAndNewlines)
    if trimmed.hasPrefix("("), trimmed.hasSuffix(")"), trimmed.count >= 2 {
      let inner = String(trimmed.dropFirst().dropLast())
      let parts = inner.split(separator: ",").map {
        String($0).trimmingCharacters(in: .whitespacesAndNewlines)
      }.filter { !$0.isEmpty }
      if parts.count >= 2 {
        return "(\(parts.map { propertyDefaultLiteral(typeText: $0, carrierLookupSource: carrierLookupSource) }.joined(separator: ", ")))"
      }
    }
    if KoReturnWrapTypeAnalysis.isOptionalType(trimmed) {
      return KoReturnWrapTypeAnalysis.typedNilLiteral(for: trimmed)
    }
    if trimmed.hasPrefix("KoRRet_") {
      return carrierDefaultLiteral(structName: trimmed, from: carrierLookupSource)
        ?? "\(trimmed)()"
    }
    if trimmed.hasPrefix("Set<"), trimmed.hasSuffix(">") {
      return "\(trimmed)()"
    }
    if trimmed.hasPrefix("Array<"), trimmed.hasSuffix(">") {
      return "[]"
    }
    if KoReturnWrapTypeAnalysis.isArrayTypeText(trimmed) {
      return "[]"
    }
    switch trimmed {
    case "UIView":
      return "UIView()"
    case "UIViewController":
      return "UIViewController()"
    case "Data":
      return "Data()"
    case "URL":
      return "URL(string: \"https://example.com/\")!"
    case "KoKernel":
      return "KoKernel()"
    case "KoResponseModel":
      return "KoResponseModel()"
    default:
      break
    }
    guard let kind = KoBasicParamType(typeText: trimmed) else { return "0" }
    switch kind {
    case .int, .uint:
      return "0"
    case .string:
      return "\"\""
    case .bool:
      return "false"
    case .double:
      return "0"
    case .cgFloat:
      return "0"
    }
  }

  /// control-flow `switch default` 等不可达路径的兜底返回值；`nil` 表示 `Void` 用裸 `return`。
  static func unreachableReturnLiteral(
    for returnTypeText: String?,
    carrierLookupSource: String? = nil
  ) -> String? {
    guard let trimmed = returnTypeText?.trimmingCharacters(in: .whitespacesAndNewlines),
          !trimmed.isEmpty
    else { return nil }
    if KoReturnWrapTypeAnalysis.isOptionalType(trimmed) {
      return "nil"
    }
    return propertyDefaultLiteral(typeText: trimmed, carrierLookupSource: carrierLookupSource)
  }

  /// 从同文件 carrier 定义生成默认实例；无源码时回退 `StructName()`。
  static func carrierDefaultLiteral(structName: String, from source: String?) -> String? {
    guard let source,
          let payload = parseCarrierPayload(structName: structName, from: source)
    else { return nil }
    if KoReturnWrapTypeAnalysis.isOptionalType(payload.typeText) {
      return "\(structName)()"
    }
    let payloadDefault = propertyDefaultLiteral(
      typeText: payload.typeText,
      carrierLookupSource: source
    )
    return "\(structName)(\(payload.property): \(payloadDefault))"
  }

  private static func parseCarrierPayload(
    structName: String,
    from source: String
  ) -> (property: String, typeText: String)? {
    let escaped = NSRegularExpression.escapedPattern(for: structName)
    guard let regex = try? NSRegularExpression(
      pattern: #"(?:struct|class) \#(escaped)\s*\{\s*var\s+(\w+)\s*:\s*([^\n=;]+)"#
    ) else { return nil }
    let ns = source as NSString
    guard let match = regex.firstMatch(in: source, range: NSRange(location: 0, length: ns.length)),
          match.numberOfRanges >= 3,
          let propRange = Range(match.range(at: 1), in: source),
          let typeRange = Range(match.range(at: 2), in: source)
    else { return nil }
    let typeText = String(source[typeRange]).trimmingCharacters(in: .whitespacesAndNewlines)
    guard !typeText.isEmpty else { return nil }
    return (String(source[propRange]), typeText)
  }
}
