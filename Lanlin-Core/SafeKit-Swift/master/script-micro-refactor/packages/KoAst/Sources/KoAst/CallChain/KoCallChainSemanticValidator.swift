import Foundation
import SwiftParser
import SwiftSyntax

enum KoCallChainSemanticValidationError: Error, CustomStringConvertible {
  case parentMethodMissing(plan: KoCallChainPlan)
  case helperMethodMissing(plan: KoCallChainPlan)
  case helperCallCountMismatch(parent: String, helper: String, expected: Int, actual: Int)
  case parentStatementMismatch(parent: String, index: Int, expected: String, actual: String)
  case helperStatementMismatch(helper: String, index: Int, expected: String, actual: String)
  case statementInventoryMismatch(parent: String, expectedCount: Int, actualCount: Int)
  case helperCallWrongPosition(parent: String, helper: String, expectedIndex: Int, actualIndex: Int)

  var description: String {
    switch self {
    case let .parentMethodMissing(plan):
      return "call-chain: parent \(plan.parentMethodName) missing in \(plan.file)"
    case let .helperMethodMissing(plan):
      return "call-chain: helper \(plan.helperMethodName) missing in \(plan.file)"
    case let .helperCallCountMismatch(parent, helper, expected, actual):
      return "call-chain: \(parent) should call \(helper)() exactly \(expected) time(s), got \(actual)"
    case let .parentStatementMismatch(parent, index, expected, actual):
      return "call-chain: \(parent) statement[\(index)] expected '\(expected)' got '\(actual)'"
    case let .helperStatementMismatch(helper, index, expected, actual):
      return "call-chain: \(helper) body[\(index)] expected '\(expected)' got '\(actual)'"
    case let .statementInventoryMismatch(parent, expectedCount, actualCount):
      return "call-chain: \(parent) statement inventory count expected \(expectedCount) got \(actualCount)"
    case let .helperCallWrongPosition(parent, helper, expectedIndex, actualIndex):
      return "call-chain: \(parent) should call \(helper)() at index \(expectedIndex), got \(actualIndex)"
    }
  }
}

enum KoCallChainSemanticValidator {
  static func validate(
    originalSources: [String: String],
    fileTexts: [String: String],
    plans: [KoCallChainPlan]
  ) throws {
    for plan in plans {
      guard let originalSource = originalSources[plan.file],
            let rewrittenSource = fileTexts[plan.file] else {
        continue
      }
      try validatePlan(plan, originalSource: originalSource, rewrittenSource: rewrittenSource)
    }
  }

  private static func validatePlan(
    _ plan: KoCallChainPlan,
    originalSource: String,
    rewrittenSource: String
  ) throws {
    guard let originalMethod = loadMethod(
      name: plan.parentMethodName,
      extendedType: plan.extendedType,
      source: originalSource,
      file: plan.file
    ) else {
      throw KoCallChainSemanticValidationError.parentMethodMissing(plan: plan)
    }

    guard let rewrittenParent = loadMethod(
      name: plan.parentMethodName,
      extendedType: plan.extendedType,
      source: rewrittenSource,
      file: plan.file
    ) else {
      throw KoCallChainSemanticValidationError.parentMethodMissing(plan: plan)
    }

    guard let rewrittenHelper = loadMethod(
      name: plan.helperMethodName,
      extendedType: plan.extendedType,
      source: rewrittenSource,
      file: plan.file
    ) else {
      throw KoCallChainSemanticValidationError.helperMethodMissing(plan: plan)
    }

    let originalStatements = originalMethod.bodyItems.map(normalizedStatement)
    let parentStatements = rewrittenParent.bodyItems.map(normalizedStatement)
    let helperStatements = rewrittenHelper.bodyItems.map(normalizedStatement)
    let extractedStatements = plan.extractedStatements.map { KoVoidMergeBodyNormalizer.normalized($0) }

    let helperCall = KoCallChainCodeGen.callText(plan.helperMethodName)
    let helperCallNorm = KoVoidMergeBodyNormalizer.normalized(helperCall)
    let helperCallCount = parentStatements.filter { $0 == helperCallNorm }.count
    guard helperCallCount == 1 else {
      throw KoCallChainSemanticValidationError.helperCallCountMismatch(
        parent: plan.parentMethodName,
        helper: plan.helperMethodName,
        expected: 1,
        actual: helperCallCount
      )
    }

    guard let callIndex = parentStatements.firstIndex(of: helperCallNorm) else {
      throw KoCallChainSemanticValidationError.helperCallCountMismatch(
        parent: plan.parentMethodName,
        helper: plan.helperMethodName,
        expected: 1,
        actual: 0
      )
    }

    guard callIndex == plan.statementRange.lowerBound else {
      throw KoCallChainSemanticValidationError.helperCallWrongPosition(
        parent: plan.parentMethodName,
        helper: plan.helperMethodName,
        expectedIndex: plan.statementRange.lowerBound,
        actualIndex: callIndex
      )
    }

    var expectedParent: [String] = []
    for index in originalStatements.indices {
      if index == plan.statementRange.lowerBound {
        expectedParent.append(helperCallNorm)
      }
      if !plan.statementRange.contains(index) {
        expectedParent.append(originalStatements[index])
      }
    }

    guard parentStatements == expectedParent else {
      let mismatch = firstMismatch(expected: expectedParent, actual: parentStatements)
      throw KoCallChainSemanticValidationError.parentStatementMismatch(
        parent: plan.parentMethodName,
        index: mismatch?.index ?? -1,
        expected: mismatch?.expected ?? "<none>",
        actual: mismatch?.actual ?? "<none>"
      )
    }

    guard helperStatements == extractedStatements else {
      let mismatch = firstMismatch(expected: extractedStatements, actual: helperStatements)
      throw KoCallChainSemanticValidationError.helperStatementMismatch(
        helper: plan.helperMethodName,
        index: mismatch?.index ?? -1,
        expected: mismatch?.expected ?? "<none>",
        actual: mismatch?.actual ?? "<none>"
      )
    }

    var inlined: [String] = []
    for statement in parentStatements {
      if statement == helperCallNorm {
        inlined.append(contentsOf: helperStatements)
      } else {
        inlined.append(statement)
      }
    }
    guard inlined == originalStatements else {
      let mismatch = firstMismatch(expected: originalStatements, actual: inlined)
      throw KoCallChainSemanticValidationError.statementInventoryMismatch(
        parent: plan.parentMethodName,
        expectedCount: mismatch?.index ?? originalStatements.count,
        actualCount: mismatch?.actual == "<missing>" ? inlined.count : (mismatch?.index ?? inlined.count)
      )
    }
  }

  private static func loadMethod(
    name: String,
    extendedType: String?,
    source: String,
    file: String
  ) -> KoCallChainCollectedMethod? {
    let tree = Parser.parse(source: source)
    return KoCallChainMethodCollector(file: file).collect(tree: tree).first {
      $0.name == name && $0.extendedType == extendedType
    }
  }

  private static func normalizedStatement(_ item: KoCallChainBodyItem) -> String {
    KoVoidMergeBodyNormalizer.normalized(item.sourceText)
  }

  private static func firstMismatch(
    expected: [String],
    actual: [String]
  ) -> (index: Int, expected: String, actual: String)? {
    let limit = max(expected.count, actual.count)
    for index in 0..<limit {
      let exp = index < expected.count ? expected[index] : "<missing>"
      let act = index < actual.count ? actual[index] : "<missing>"
      if exp != act {
        return (index, exp, act)
      }
    }
    return nil
  }
}
