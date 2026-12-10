import Foundation
import SwiftParser
import SwiftSyntax

enum KoVoidMergeValidationError: Error, CustomStringConvertible {
  case unresolvedCall(method: String, file: String)
  case emptyMergedBranch(method: String, branch: String)
  case duplicateMergedMethodNames([String])
  case mergedNameCollidesWithExisting(String)

  var description: String {
    switch self {
    case let .unresolvedCall(method, file):
      return "void-merge: removed method \(method) still referenced in \(file)"
    case let .emptyMergedBranch(method, branch):
      return "void-merge: merged method \(method) branch \(branch) has no body statements"
    case let .duplicateMergedMethodNames(names):
      return "void-merge: duplicate merged method names: \(names.joined(separator: ", "))"
    case let .mergedNameCollidesWithExisting(name):
      return "void-merge: merged method name collides with existing method: \(name)"
    }
  }
}

enum KoVoidMergeValidator {
  static func validate(
    fileTexts: [String: String],
    plans: [KoVoidMergePlan],
    reservedNames: Set<String> = []
  ) throws {
    let removedNames = Set(plans.flatMap(\.removedMethodNames))
    guard !removedNames.isEmpty else { return }

    for (file, text) in fileTexts {
      for name in removedNames {
        if containsCall(to: name, source: text) {
          throw KoVoidMergeValidationError.unresolvedCall(method: name, file: file)
        }
      }
    }

    for plan in plans {
      for branch in plan.branches {
        guard !branch.bodyStatements.isEmpty else {
          throw KoVoidMergeValidationError.emptyMergedBranch(
            method: plan.mergedMethodName,
            branch: branch.originalMethodName
          )
        }
      }
    }

    let mergedNames = plans.map(\.mergedMethodName)
    if Set(mergedNames).count != mergedNames.count {
      throw KoVoidMergeValidationError.duplicateMergedMethodNames(mergedNames)
    }
    for name in mergedNames where reservedNames.contains(name) {
      throw KoVoidMergeValidationError.mergedNameCollidesWithExisting(name)
    }
  }

  private static func containsCall(to methodName: String, source: String) -> Bool {
    let tree = Parser.parse(source: source)
    let visitor = CallProbe(methodName: methodName)
    visitor.walk(tree)
    return visitor.found
  }

  private final class CallProbe: SyntaxVisitor {
    let methodName: String
    var found = false

    init(methodName: String) {
      self.methodName = methodName
      super.init(viewMode: .sourceAccurate)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
      if Self.name(from: node) == methodName, node.arguments.isEmpty {
        found = true
        return .skipChildren
      }
      return .visitChildren
    }

    private static func name(from node: FunctionCallExprSyntax) -> String? {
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
