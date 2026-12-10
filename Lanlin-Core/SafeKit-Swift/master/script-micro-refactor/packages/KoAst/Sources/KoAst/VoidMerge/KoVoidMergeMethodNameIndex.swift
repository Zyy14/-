import SwiftParser
import SwiftSyntax

/// 扫描目标源码中所有 `ko_*` 方法名，供合并方法命名去重。
enum KoVoidMergeMethodNameIndex {
  static func collectKoMethodNames(in files: [KoSourceFile]) -> Set<String> {
    var names = Set<String>()
    for file in files where !file.relativePath.hasSuffix("KoDelegates.swift") {
      let tree = KoSyntaxParser.parse(file: file)
      names.formUnion(KoMethodNameCollector().collect(tree: tree))
    }
    return names
  }
}

private final class KoMethodNameCollector: SyntaxVisitor {
  private var names = Set<String>()

  init() {
    super.init(viewMode: .sourceAccurate)
  }

  func collect(tree: SourceFileSyntax) -> Set<String> {
    names = []
    walk(tree)
    return names
  }

  override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
    let name = node.name.text
    if name.hasPrefix("ko_") {
      names.insert(name)
    }
    return .skipChildren
  }
}
