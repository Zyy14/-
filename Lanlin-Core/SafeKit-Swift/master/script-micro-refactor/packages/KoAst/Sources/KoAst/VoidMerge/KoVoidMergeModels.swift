import Foundation

struct KoVoidMergeCollectedMethod: Equatable {
  let name: String
  let file: String
  let extendedType: String?
  let isStatic: Bool
  let hasObjcAttribute: Bool
  let isOverride: Bool
  let availabilityAttributes: [String]
  let bodyStatements: [String]
}

struct KoVoidMergeBranch: Equatable {
  let originalMethodName: String
  let sourceFile: String
  /// 分支判别用的字面量文本，如 `"A1"`、`1`。
  let discriminatorLiteral: String
  /// 条件比较右值（`if`）或 `case` 标签（`switch`）。
  let compareLiteral: String
  let bodyStatements: [String]
  /// 分支体需 `if #available` 包裹时的平台版本，如 `iOS 14.0`。
  let availabilityGuard: String?

  init(
    originalMethodName: String,
    sourceFile: String,
    discriminatorLiteral: String,
    compareLiteral: String,
    bodyStatements: [String],
    availabilityGuard: String? = nil
  ) {
    self.originalMethodName = originalMethodName
    self.sourceFile = sourceFile
    self.discriminatorLiteral = discriminatorLiteral
    self.compareLiteral = compareLiteral
    self.bodyStatements = bodyStatements
    self.availabilityGuard = availabilityGuard
  }
}

enum KoVoidMergeDispatchStyle: Equatable {
  case ifElse
  case switchExpr
}

struct KoVoidMergePlan: Equatable {
  /// 合并后方法声明写入的文件（同 extendedType 下可跨文件）。
  let insertFile: String
  let extendedType: String?
  let isStatic: Bool
  let mergedMethodName: String
  let paramName: String
  let paramTypeText: String
  let dispatchStyle: KoVoidMergeDispatchStyle
  let branches: [KoVoidMergeBranch]

  init(
    insertFile: String,
    extendedType: String?,
    isStatic: Bool,
    mergedMethodName: String,
    paramName: String,
    paramTypeText: String,
    dispatchStyle: KoVoidMergeDispatchStyle = .ifElse,
    branches: [KoVoidMergeBranch]
  ) {
    self.insertFile = insertFile
    self.extendedType = extendedType
    self.isStatic = isStatic
    self.mergedMethodName = mergedMethodName
    self.paramName = paramName
    self.paramTypeText = paramTypeText
    self.dispatchStyle = dispatchStyle
    self.branches = branches
  }

  var removedMethodNames: [String] {
    branches.map(\.originalMethodName)
  }

  func methodKey(for name: String) -> String {
    KoVoidMergePlanCatalog.key(name: name, isStatic: isStatic)
  }
}

struct KoVoidMergePlannerResult: Equatable {
  let eligibleTotal: Int
  let pickedTotal: Int
  let mergedGroups: Int
  let removedMethods: Int
  let plans: [KoVoidMergePlan]
}

struct KoVoidMergeTransformReport: Equatable {
  let seedLabel: String
  let seedValue: UInt64
  let dryRun: Bool
  let eligibleTotal: Int
  let pickedTotal: Int
  let mergedGroups: Int
  let removedMethods: Int
  let modifiedFiles: Int
  let writtenFiles: Int

  func summaryText() -> String {
    var lines: [String] = []
    lines.append("KoAst void-merge report")
    lines.append("seed=\(seedLabel) seed_value=\(seedValue) mode=\(dryRun ? "dry-run" : "in-place")")
    lines.append(
      "eligible_void_noarg_total=\(eligibleTotal) picked=\(pickedTotal) "
        + "merged_groups=\(mergedGroups) removed_methods=\(removedMethods)"
    )
    lines.append("modified_files=\(modifiedFiles) written_files=\(writtenFiles)")
    return lines.joined(separator: "\n")
  }
}

enum KoVoidMergePlanCatalog {
  static func key(name: String, isStatic: Bool) -> String {
    isStatic ? "static::\(name)" : "instance::\(name)"
  }

  static func build(plans: [KoVoidMergePlan]) -> [String: KoVoidMergeCallReplacement] {
    var catalog: [String: KoVoidMergeCallReplacement] = [:]
    for plan in plans {
      for branch in plan.branches {
        let key = plan.methodKey(for: branch.originalMethodName)
        catalog[key] = KoVoidMergeCallReplacement(
          mergedMethodName: plan.mergedMethodName,
          argumentLiteral: branch.discriminatorLiteral,
          isStatic: plan.isStatic
        )
      }
    }
    return catalog
  }
}

struct KoVoidMergeCallReplacement: Equatable {
  let mergedMethodName: String
  let argumentLiteral: String
  let isStatic: Bool
}

struct KoVoidMergeContextKey: Hashable {
  let extendedType: String?
  let isStatic: Bool
}
