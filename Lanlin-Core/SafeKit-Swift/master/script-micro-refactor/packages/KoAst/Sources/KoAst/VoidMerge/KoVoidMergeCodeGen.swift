import Foundation

enum KoVoidMergeCodeGen {
  static func renderMethod(_ plan: KoVoidMergePlan, bodyIndent: String = "    ") -> String {
    switch plan.dispatchStyle {
    case .ifElse:
      return renderIfElseMethod(plan, bodyIndent: bodyIndent)
    case .switchExpr:
      return renderSwitchMethod(plan, bodyIndent: bodyIndent)
    }
  }

  private static func renderIfElseMethod(_ plan: KoVoidMergePlan, bodyIndent: String) -> String {
    let branchIndent = bodyIndent + "    "
    let stmtIndent = branchIndent + "    "
    var lines: [String] = []
    let staticPrefix = plan.isStatic ? "static " : ""
    lines.append("\(bodyIndent)\(staticPrefix)func \(plan.mergedMethodName)(_ \(plan.paramName): \(plan.paramTypeText)) {")
    for (index, branch) in plan.branches.enumerated() {
      if index == 0 {
        lines.append("\(branchIndent)if \(plan.paramName) == \(branch.compareLiteral) {")
      } else {
        lines.append("\(branchIndent)} else if \(plan.paramName) == \(branch.compareLiteral) {")
      }
      appendBranchBody(branch, stmtIndent: stmtIndent, to: &lines)
    }
    if !plan.branches.isEmpty {
      lines.append("\(branchIndent)}")
    }
    lines.append("\(bodyIndent)}")
    return lines.joined(separator: "\n")
  }

  private static func renderSwitchMethod(_ plan: KoVoidMergePlan, bodyIndent: String) -> String {
    let branchIndent = bodyIndent + "    "
    let stmtIndent = branchIndent + "    "
    var lines: [String] = []
    let staticPrefix = plan.isStatic ? "static " : ""
    lines.append("\(bodyIndent)\(staticPrefix)func \(plan.mergedMethodName)(_ \(plan.paramName): \(plan.paramTypeText)) {")
    lines.append("\(branchIndent)switch \(plan.paramName) {")
    for branch in plan.branches {
      lines.append("\(branchIndent)case \(branch.compareLiteral):")
      appendBranchBody(branch, stmtIndent: stmtIndent, to: &lines)
    }
    lines.append("\(branchIndent)default:")
    lines.append("\(stmtIndent)break")
    lines.append("\(branchIndent)}")
    lines.append("\(bodyIndent)}")
    return lines.joined(separator: "\n")
  }

  private static func appendBranchBody(
    _ branch: KoVoidMergeBranch,
    stmtIndent: String,
    to lines: inout [String]
  ) {
    if branch.bodyStatements.isEmpty {
      lines.append("\(stmtIndent)// merged from \(branch.originalMethodName)")
    } else if let guardVersion = branch.availabilityGuard {
      let innerIndent = stmtIndent + "    "
      lines.append("\(stmtIndent)if #available(\(guardVersion), *) {")
      lines.append(
        contentsOf: KoVoidMergeBodyExtractor.indentBranchBody(branch.bodyStatements, baseIndent: innerIndent)
      )
      lines.append("\(stmtIndent)}")
    } else {
      for stmt in KoVoidMergeBodyExtractor.indentBranchBody(branch.bodyStatements, baseIndent: stmtIndent) {
        lines.append(stmt)
      }
    }
  }

  static func callText(
    replacement: KoVoidMergeCallReplacement,
    callIsStatic: Bool
  ) -> String {
    let arg = replacement.argumentLiteral
    if callIsStatic {
      return "\(replacement.mergedMethodName)(\(arg))"
    }
    return "\(replacement.mergedMethodName)(\(arg))"
  }
}
