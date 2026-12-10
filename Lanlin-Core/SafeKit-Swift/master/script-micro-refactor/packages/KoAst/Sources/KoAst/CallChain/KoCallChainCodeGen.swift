import Foundation

enum KoCallChainCodeGen {
  static func renderHelper(_ plan: KoCallChainPlan, bodyIndent: String = "    ") -> String {
    let staticPrefix = plan.isStatic ? "static " : ""
    let stmtIndent = bodyIndent + "    "
    var lines: [String] = []
    lines.append("\(bodyIndent)\(staticPrefix)func \(plan.helperMethodName)() {")
    for statement in KoVoidMergeBodyExtractor.indentBranchBody(
      plan.extractedStatements,
      baseIndent: stmtIndent
    ) {
      lines.append(statement)
    }
    lines.append("\(bodyIndent)}")
    return lines.joined(separator: "\n")
  }

  static func callText(_ helperName: String) -> String {
    helperName + "()"
  }
}
