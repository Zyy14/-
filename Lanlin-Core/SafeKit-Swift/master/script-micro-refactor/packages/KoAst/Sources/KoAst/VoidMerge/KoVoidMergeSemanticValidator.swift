import Foundation
import SwiftParser
import SwiftSyntax

enum KoVoidMergeSemanticValidationError: Error, CustomStringConvertible {
  case bodyContentMissing(method: String, branch: String, line: String)
  case bodyContentChanged(method: String, branch: String)
  case duplicateDiscriminator(method: String, literal: String)
  case callCountMismatch(method: String, merged: String, literal: String, expected: Int, actual: Int)
  case mergedCallUsesUnknownLiteral(merged: String, literal: String)

  var description: String {
    switch self {
    case let .bodyContentMissing(method, branch, line):
      return "void-merge: merged \(method) branch \(branch) missing body line: \(line)"
    case let .bodyContentChanged(method, branch):
      return "void-merge: merged \(method) branch \(branch) body differs from original method"
    case let .duplicateDiscriminator(method, literal):
      return "void-merge: merged \(method) has duplicate discriminator \(literal)"
    case let .callCountMismatch(method, merged, literal, expected, actual):
      return "void-merge: call count mismatch for \(method) -> \(merged)(\(literal)): expected \(expected), got \(actual). "
        + "Restore ios/Runner/src from pre-refactor sources (KoWebLogic.swift etc.) before re-running the pipeline."
    case let .mergedCallUsesUnknownLiteral(merged, literal):
      return "void-merge: \(merged) called with unmapped literal \(literal)"
    }
  }
}

enum KoVoidMergeSemanticValidator {
  static func validate(
    originalSources: [String: String],
    fileTexts: [String: String],
    plans: [KoVoidMergePlan]
  ) throws {
    for plan in plans {
      try validateDiscriminators(plan)
      for branch in plan.branches {
        try validateBranchBodyPreserved(
          plan: plan,
          branch: branch,
          originalSources: originalSources
        )
        try validateRenderedBranchContainsBody(plan: plan, branch: branch)
      }
      try validateCallSiteMapping(
        plan: plan,
        originalSources: originalSources,
        fileTexts: fileTexts
      )
    }
  }

  private static func validateDiscriminators(_ plan: KoVoidMergePlan) throws {
    let literals = plan.branches.map(\.discriminatorLiteral)
    if Set(literals).count != literals.count {
      let dup = literals.first { literal in literals.filter { $0 == literal }.count > 1 } ?? "?"
      throw KoVoidMergeSemanticValidationError.duplicateDiscriminator(
        method: plan.mergedMethodName,
        literal: dup
      )
    }
  }

  private static func validateBranchBodyPreserved(
    plan: KoVoidMergePlan,
    branch: KoVoidMergeBranch,
    originalSources: [String: String]
  ) throws {
    let planned = KoVoidMergeBodyNormalizer.normalized(branch.bodyStatements.joined(separator: "\n"))
    guard !planned.isEmpty else {
      throw KoVoidMergeSemanticValidationError.bodyContentChanged(
        method: plan.mergedMethodName,
        branch: branch.originalMethodName
      )
    }
    guard let source = originalSources[branch.sourceFile],
          let original = KoVoidMergeOriginalBodyLoader.bodyText(
            methodName: branch.originalMethodName,
            source: source
          ) else {
      return
    }
    let normalizedOriginal = KoVoidMergeBodyNormalizer.normalized(original)
    guard planned == normalizedOriginal else {
      throw KoVoidMergeSemanticValidationError.bodyContentChanged(
        method: plan.mergedMethodName,
        branch: branch.originalMethodName
      )
    }
  }

  private static func validateRenderedBranchContainsBody(
    plan: KoVoidMergePlan,
    branch: KoVoidMergeBranch
  ) throws {
    let rendered = KoVoidMergeCodeGen.renderMethod(plan)
    let body = branch.bodyStatements.joined(separator: "\n")
    for line in KoVoidMergeBodyNormalizer.significantLines(body) {
      guard rendered.contains(line) else {
        throw KoVoidMergeSemanticValidationError.bodyContentMissing(
          method: plan.mergedMethodName,
          branch: branch.originalMethodName,
          line: line
        )
      }
    }
  }

  private static func validateCallSiteMapping(
    plan: KoVoidMergePlan,
    originalSources: [String: String],
    fileTexts: [String: String]
  ) throws {
    for branch in plan.branches {
      let expected = countCalls(
        in: originalSources,
        methodName: branch.originalMethodName,
        isStatic: plan.isStatic
      )
      let actual = countMergedCalls(
        in: fileTexts,
        mergedName: plan.mergedMethodName,
        literal: branch.discriminatorLiteral,
        isStatic: plan.isStatic
      )
      guard expected == actual else {
        throw KoVoidMergeSemanticValidationError.callCountMismatch(
          method: branch.originalMethodName,
          merged: plan.mergedMethodName,
          literal: branch.discriminatorLiteral,
          expected: expected,
          actual: actual
        )
      }
    }

    let allowedLiterals = Set(plan.branches.map(\.discriminatorLiteral))
    for (_, text) in fileTexts {
      for literal in mergedCallLiterals(in: text, mergedName: plan.mergedMethodName) {
        guard allowedLiterals.contains(literal) else {
          throw KoVoidMergeSemanticValidationError.mergedCallUsesUnknownLiteral(
            merged: plan.mergedMethodName,
            literal: literal
          )
        }
      }
    }
  }

  private static func countCalls(
    in sources: [String: String],
    methodName: String,
    isStatic: Bool
  ) -> Int {
    sources.values.reduce(0) { partial, source in
      partial + CallCounter(methodName: methodName, isStatic: isStatic, mergedName: nil, literal: nil)
        .count(in: source)
    }
  }

  private static func countMergedCalls(
    in sources: [String: String],
    mergedName: String,
    literal: String,
    isStatic: Bool
  ) -> Int {
    sources.values.reduce(0) { partial, source in
      partial + CallCounter(
        methodName: mergedName,
        isStatic: isStatic,
        mergedName: mergedName,
        literal: literal
      ).count(in: source)
    }
  }

  private static func mergedCallLiterals(in source: String, mergedName: String) -> [String] {
    CallCounter(methodName: mergedName, isStatic: false, mergedName: mergedName, literal: nil)
      .literals(in: source)
  }

  private final class CallCounter {
    let methodName: String
    let isStatic: Bool
    let mergedName: String?
    let literal: String?

    init(methodName: String, isStatic: Bool, mergedName: String?, literal: String?) {
      self.methodName = methodName
      self.isStatic = isStatic
      self.mergedName = mergedName
      self.literal = literal
    }

    func count(in source: String) -> Int {
      let counter = Counter(methodName: methodName, isStatic: isStatic, mergedName: mergedName, literal: literal)
      counter.run(on: Parser.parse(source: source))
      return counter.total
    }

    func literals(in source: String) -> [String] {
      let collector = LiteralCollector(methodName: methodName)
      collector.run(on: Parser.parse(source: source))
      return collector.literals
    }

    private final class Counter: SyntaxVisitor {
      let methodName: String
      let isStatic: Bool
      let mergedName: String?
      let literal: String?
      var total = 0

      init(methodName: String, isStatic: Bool, mergedName: String?, literal: String?) {
        self.methodName = methodName
        self.isStatic = isStatic
        self.mergedName = mergedName
        self.literal = literal
        super.init(viewMode: .sourceAccurate)
      }

      func run(on tree: SourceFileSyntax) {
        total = 0
        walk(tree)
      }

      override func visit(_ node: FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
        guard KoVoidMergeCallClassification.methodName(from: node) == methodName else {
          return .visitChildren
        }
        if let literal {
          guard node.arguments.count == 1,
                node.arguments.first?.expression.trimmedDescription == literal else {
            return .visitChildren
          }
        } else {
          guard node.arguments.isEmpty else { return .visitChildren }
        }
        if KoVoidMergeCallClassification.callLooksStatic(node.calledExpression) == isStatic {
          total += 1
          return .skipChildren
        }
        return .visitChildren
      }

      private static func callName(from node: FunctionCallExprSyntax) -> String? {
        KoVoidMergeCallClassification.methodName(from: node)
      }

      private static func callLooksStatic(_ expression: ExprSyntax) -> Bool {
        KoVoidMergeCallClassification.callLooksStatic(expression)
      }
    }

    private final class LiteralCollector: SyntaxVisitor {
      let methodName: String
      var literals: [String] = []

      init(methodName: String) {
        self.methodName = methodName
        super.init(viewMode: .sourceAccurate)
      }

      func run(on tree: SourceFileSyntax) {
        literals = []
        walk(tree)
      }

      override func visit(_ node: FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
        guard Self.callName(from: node) == methodName,
              node.arguments.count == 1 else { return .visitChildren }
        literals.append(node.arguments.first!.expression.trimmedDescription)
        return .skipChildren
      }

      private static func callName(from node: FunctionCallExprSyntax) -> String? {
        if let member = node.calledExpression.as(MemberAccessExprSyntax.self) {
          return member.declName.baseName.text
        }
        if let ref = node.calledExpression.as(DeclReferenceExprSyntax.self) {
          return ref.baseName.text
        }
        return nil
      }
    }
  }
}

private extension SyntaxProtocol {
  var trimmedDescription: String {
    description.trimmingCharacters(in: .whitespacesAndNewlines)
  }
}
