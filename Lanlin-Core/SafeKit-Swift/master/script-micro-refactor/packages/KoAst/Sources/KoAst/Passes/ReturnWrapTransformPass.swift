import Foundation

struct ReturnWrapTransformPass {
  let seed: UInt64
  let seedLabel: String
  let inPlace: Bool
  let config: KoReturnWrapTransformConfig

  init(
    seed: UInt64,
    seedLabel: String,
    inPlace: Bool = true,
    config: KoReturnWrapTransformConfig = KoAstConfig.shared.transformReturnWrap
  ) {
    self.seed = seed
    self.seedLabel = seedLabel
    self.inPlace = inPlace
    self.config = config
  }

  func run(paths: [URL]) throws -> KoReturnWrapTransformReport {
    let targetPaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
    let files = try KoSourceFile.collectSwiftFiles(at: targetPaths)

    var methods: [KoReturnWrapCollectedMethod] = []
    for file in files where !file.relativePath.hasSuffix("KoDelegates.swift") {
      let tree = KoSyntaxParser.parse(file: file)
      methods.append(
        contentsOf: KoReturnWrapMethodCollector(file: file.relativePath).collect(tree: tree)
      )
    }

    let planner = KoReturnWrapPlanner(seed: seed, config: config)
    let dedupedMethods = dedupeMethods(methods)
    let planResult = planner.build(from: dedupedMethods)
    let catalog = KoReturnWrapPlanCatalog.build(plans: planResult.plans)
    let carrierCount = Set(
      planResult.plans.compactMap {
        if case let .carrier(c, _, _) = $0.strategy { return c.structName }
        return nil
      }
    ).count

    var modifiedFiles = 0
    var writtenFiles = 0
    var fileTexts: [String: String] = [:]

    for file in files {
      fileTexts[file.relativePath] = file.text
    }

    for file in files {
      guard let updated = KoReturnWrapMethodRewriter.rewrite(
        source: file.text,
        plans: planResult.plans,
        fileName: file.relativePath,
        appendLocalCarriers: true
      ) else { continue }
      fileTexts[file.relativePath] = updated
    }

    for file in files {
      let current = fileTexts[file.relativePath] ?? file.text
      if let updated = KoReturnWrapCallRewriter.rewrite(
        source: current,
        catalog: catalog,
        fileName: file.relativePath
      ) {
        fileTexts[file.relativePath] = updated
      }
    }

    modifiedFiles = 0
    if inPlace {
      for file in files {
        let finalText = fileTexts[file.relativePath] ?? file.text
        guard finalText != file.text else { continue }
        try finalText.write(to: file.url, atomically: true, encoding: .utf8)
        modifiedFiles += 1
        writtenFiles += 1
      }
    } else {
      modifiedFiles = fileTexts.filter { entry in
        files.first(where: { $0.relativePath == entry.key })?.text != entry.value
      }.count
    }

    return KoReturnWrapTransformReport(
      seedLabel: seedLabel,
      seedValue: seed,
      dryRun: !inPlace,
      voidEligible: planResult.voidEligible,
      voidPicked: planResult.voidPicked,
      valueEligible: planResult.valueEligible,
      valuePicked: planResult.valuePicked,
      appliedMethods: planResult.plans.count,
      carrierTypes: carrierCount,
      modifiedFiles: modifiedFiles,
      writtenFiles: writtenFiles
    )
  }

  /// 同名 `ko_*` 可在多文件重复声明；return-wrap 计划按 methodKey 只保留首次出现。
  private func dedupeMethods(_ methods: [KoReturnWrapCollectedMethod]) -> [KoReturnWrapCollectedMethod] {
    var seen = Set<String>()
    var result: [KoReturnWrapCollectedMethod] = []
    for method in methods {
      let key = KoReturnWrapPlanCatalog.key(name: method.name, isStatic: method.isStatic)
      guard seen.insert(key).inserted else { continue }
      result.append(method)
    }
    return result
  }
}
