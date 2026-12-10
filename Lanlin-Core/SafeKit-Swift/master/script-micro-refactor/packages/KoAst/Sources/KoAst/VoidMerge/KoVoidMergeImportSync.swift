import Foundation

/// 跨文件合并后，为目标文件补齐合并方法体所需的 `import`。
enum KoVoidMergeImportSync {
  static func apply(plans: [KoVoidMergePlan], fileTexts: inout [String: String], sources: [String: String]) {
    guard !plans.isEmpty else { return }
    for plan in plans {
      guard var text = fileTexts[plan.insertFile] else { continue }
      let imports = requiredImports(for: plan, sources: sources)
      guard !imports.isEmpty else { continue }
      text = KoRegroupFileMerger.mergeImports(into: text, imports: Array(imports))
      fileTexts[plan.insertFile] = text
    }
  }

  private static func requiredImports(for plan: KoVoidMergePlan, sources: [String: String]) -> Set<String> {
    var result = Set<String>()
    let bodyText = plan.branches.flatMap(\.bodyStatements).joined(separator: "\n")
    result.formUnion(KoRegroupImportMap.imports(for: scanTypes(in: bodyText)))
    for branch in plan.branches where branch.sourceFile != plan.insertFile {
      if let source = sources[branch.sourceFile] {
        result.formUnion(extractImports(from: source))
      }
    }
    return result
  }

  private static func extractImports(from source: String) -> Set<String> {
    Set(
      source.components(separatedBy: "\n").compactMap { line -> String? in
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        if trimmed.hasPrefix("import ") || trimmed.hasPrefix("@preconcurrency import ") {
          return trimmed
        }
        return nil
      }
    )
  }

  private static func scanTypes(in text: String) -> Set<String> {
    let known = [
      "UIView", "UIViewController", "WKWebView", "WKNavigation", "WKNavigationDelegate", "WKUIDelegate",
      "WKScriptMessage", "WKUserContentController", "WKUserScript", "WKWebViewConfiguration",
      "SKPaymentQueue", "SKPaymentTransaction", "SKProductsRequest", "SKProductsResponse", "SKStoreReviewController",
      "ADJAttribution", "ADJEvent", "ADJConfig", "Adjust", "NWPathMonitor", "NWPath", "Notification",
      "DispatchQueue", "SVProgressHUD", "SFSafariViewController", "ApplicationDelegate", "AppEvents", "UIWindowScene", "UIApplication",
      "UIScreen", "UIResponder", "KoWebView", "KoKernel", "KoResponseModel",
    ]
    return Set(known.filter { text.contains($0) })
  }
}
