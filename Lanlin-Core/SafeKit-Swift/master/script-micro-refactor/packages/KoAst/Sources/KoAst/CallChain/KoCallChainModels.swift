import Foundation

struct KoCallChainBodyItem: Equatable {
  let index: Int
  let sourceText: String
  let isEligibleVoidKoCall: Bool
}

struct KoCallChainCollectedMethod: Equatable {
  let name: String
  let file: String
  let extendedType: String?
  let isStatic: Bool
  let hasObjcAttribute: Bool
  let isOverride: Bool
  let bodyItems: [KoCallChainBodyItem]
}

struct KoCallChainPlan: Equatable {
  let file: String
  let extendedType: String?
  let isStatic: Bool
  let parentMethodName: String
  let helperMethodName: String
  let statementRange: Range<Int>
  let extractedStatements: [String]
}

struct KoCallChainTransformConfig: Equatable {
  let minSelectPercent: Int
  let maxSelectPercent: Int
  let minChainLength: Int

  static let fallback = KoCallChainTransformConfig(
    minSelectPercent: 50,
    maxSelectPercent: 90,
    minChainLength: 2
  )
}

struct KoCallChainPlannerResult: Equatable {
  let eligibleTotal: Int
  let pickedTotal: Int
  let plans: [KoCallChainPlan]
}

struct KoCallChainTransformReport: Equatable {
  let seedLabel: String
  let seedValue: UInt64
  let dryRun: Bool
  let eligibleTotal: Int
  let pickedTotal: Int
  let extractedChains: Int
  let modifiedFiles: Int
  let writtenFiles: Int

  func summaryText() -> String {
    var lines: [String] = []
    lines.append("KoAst call-chain report")
    lines.append("seed=\(seedLabel) seed_value=\(seedValue) mode=\(dryRun ? "dry-run" : "in-place")")
    lines.append(
      "eligible_methods=\(eligibleTotal) picked=\(pickedTotal) extracted_chains=\(extractedChains)"
    )
    lines.append("modified_files=\(modifiedFiles) written_files=\(writtenFiles)")
    return lines.joined(separator: "\n")
  }
}
