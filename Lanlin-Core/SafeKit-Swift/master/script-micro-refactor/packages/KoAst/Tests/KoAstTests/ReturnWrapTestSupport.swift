import SwiftParser
import XCTest
@testable import KoAst

enum ReturnWrapTestSupport {
  static let header = """
  import UIKit
  class KoKernel {}
  """

  static func wrap(_ body: String, method: String = "ko_test", returnClause: String = "") -> String {
    """
    \(header)
    extension KoKernel {
        func \(method)()\(returnClause) {
            \(body)
        }
    }
    """
  }

  static func wrapWithCaller(
    _ body: String,
    caller: String,
    method: String = "ko_value",
    returnClause: String = " -> String"
  ) -> String {
    """
    \(header)
    extension KoKernel {
        func \(method)()\(returnClause) {
            \(body)
        }
        func ko_caller() {
            \(caller)
        }
    }
    """
  }

  static func wrapStatic(
    _ body: String,
    method: String = "ko_static",
    returnClause: String = " -> String",
    caller: String? = nil
  ) -> String {
    let callerBlock: String
    if let caller {
      callerBlock = """
          func ko_use_static() {
              \(caller)
          }
      """
    } else {
      callerBlock = ""
    }
    return """
    \(header)
    extension KoKernel {
        static func \(method)()\(returnClause) {
            \(body)
        }
    \(callerBlock)
    }
    """
  }

  static func makeTempDir(prefix: String = "ko-rw-pass") throws -> URL {
    let dir = FileManager.default.temporaryDirectory
      .appendingPathComponent("\(prefix)-\(UUID().uuidString)", isDirectory: true)
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    return dir
  }

  static func writeFixture(_ source: String, dir: URL, name: String = "KoFixture.swift") throws -> URL {
    let url = dir.appendingPathComponent(name)
    try source.write(to: url, atomically: true, encoding: .utf8)
    return url
  }

  static func collect(_ source: String, path: String = "KoUnit.swift") -> [KoReturnWrapCollectedMethod] {
    let file = KoSourceFile(url: URL(fileURLWithPath: "/tmp/\(path)"), relativePath: path, text: source)
    return KoReturnWrapMethodCollector(file: path).collect(tree: KoSyntaxParser.parse(file: file))
  }

  static func applyMethod(
    source: String,
    plan: KoReturnWrapPlan,
    path: String = "KoUnit.swift"
  ) -> String {
    guard let out = KoReturnWrapMethodRewriter.rewrite(
      source: source,
      plans: [plan],
      fileName: path,
      appendLocalCarriers: true
    ) else {
      XCTFail("method rewrite nil")
      return source
    }
    return out
  }

  static func applyCalls(
    source: String,
    plan: KoReturnWrapPlan,
    path: String = "KoUnit.swift"
  ) -> String {
    let catalog = KoReturnWrapPlanCatalog.build(plans: [plan])
    return KoReturnWrapCallRewriter.rewrite(source: source, catalog: catalog, fileName: path) ?? source
  }

  static func method(
    _ name: String = "ko_test",
    isVoid: Bool = true,
    returnType: String? = nil,
    isStatic: Bool = false,
    file: String = "KoUnit.swift"
  ) -> KoReturnWrapCollectedMethod {
    KoReturnWrapCollectedMethod(
      name: name,
      file: file,
      isStatic: isStatic,
      hasObjcAttribute: false,
      isOverride: false,
      returnTypeText: isVoid ? nil : (returnType ?? "String")
    )
  }

  static func applyFull(
    source: String,
    plan: KoReturnWrapPlan,
    path: String = "KoUnit.swift"
  ) -> String {
    var out = applyMethod(source: source, plan: plan, path: path)
    out = applyCalls(source: out, plan: plan, path: path)
    return out
  }

  static func voidPlan(
    _ name: String,
    newReturnType: String,
    literalSeed: UInt64 = 1,
    isStatic: Bool = false
  ) -> KoReturnWrapPlan {
    KoReturnWrapPlan(
      method: method(name, isVoid: true, isStatic: isStatic),
      strategy: .voidToTyped(newReturnType: newReturnType, literalSeed: literalSeed)
    )
  }

  static func expectedVoidLiterals(
    returnType: String,
    literalSeed: UInt64,
    count: Int
  ) -> [String] {
    let source = KoReturnWrapVoidLiteralSource(returnType: returnType, literalSeed: literalSeed)
    return (0..<count).map { _ in source.nextLiteral() }
  }

  static func voidLiteralSeedWithDistinctInts(count: Int) -> UInt64 {
    for seed in UInt64(1)..<5_000 {
      let literals = expectedVoidLiterals(returnType: "Int", literalSeed: seed, count: count)
      if Set(literals).count == count { return seed }
    }
    return 1
  }

  static func schema(_ key: String, _ typeText: String) -> KoReturnWrapExtraSchema {
    KoReturnWrapExtraSchema(key: key, typeText: typeText)
  }

  static func collectionPlan(
    name: String,
    returnType: String,
    kind: KoReturnWrapCollectionKind,
    extraSchemas: [KoReturnWrapExtraSchema],
    wrapSeed: UInt64 = 1,
    isStatic: Bool = false
  ) -> KoReturnWrapPlan {
    KoReturnWrapPlan(
      method: method(name, isVoid: false, returnType: returnType, isStatic: isStatic),
      strategy: .collection(
        kind: kind,
        extraSchemas: extraSchemas,
        wrapSeed: wrapSeed,
        access: KoReturnWrapAccess(
          suffix: KoReturnWrapLiteralFactory.accessSuffix(
            kind: kind,
            originalType: returnType,
            extraSchemas: extraSchemas
          )
        )
      )
    )
  }

  static func expectedCollectionWrap(
    payload: String,
    kind: KoReturnWrapCollectionKind,
    returnType: String,
    extraSchemas: [KoReturnWrapExtraSchema],
    wrapSeed: UInt64,
    atSite siteIndex: Int = 0
  ) -> String {
    let source = KoReturnWrapExtraLiteralSource(seed: wrapSeed)
    for _ in 0..<siteIndex {
      _ = source.slots(from: extraSchemas)
    }
    let extras = source.slots(from: extraSchemas)
    return KoReturnWrapLiteralFactory.wrapExpression(
      payload,
      kind: kind,
      originalType: returnType,
      extras: extras
    )
  }

  static func expectedCarrierWrap(
    payload: String,
    carrier: KoReturnWrapCarrierPlan,
    wrapSeed: UInt64,
    atSite siteIndex: Int = 0,
    outerIndent: String = "        ",
    useClosure: Bool = true
  ) -> String {
    let source = KoReturnWrapExtraLiteralSource(seed: wrapSeed)
    for _ in 0..<siteIndex {
      _ = source.slots(from: carrier.extraProperties)
    }
    let extras = source.slots(from: carrier.extraProperties)
    return KoReturnWrapCarrierCodegen.wrapExpression(
      payload,
      carrier: carrier,
      extraSlots: extras,
      outerIndent: outerIndent,
      useClosure: useClosure
    )
  }
}
