import Foundation

struct CallChainTransformPass {
  let seed: UInt64
  let seedLabel: String
  let inPlace: Bool
  let config: KoCallChainTransformConfig

  init(
    seed: UInt64,
    seedLabel: String,
    inPlace: Bool = true,
    config: KoCallChainTransformConfig = KoAstConfig.shared.transformCallChain
  ) {
    self.seed = seed
    self.seedLabel = seedLabel
    self.inPlace = inPlace
    self.config = config
  }

  func run(paths: [URL]) throws -> KoCallChainTransformReport {
    let targetPaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
    let files = try KoSourceFile.collectSwiftFiles(at: targetPaths)

    var methods: [KoCallChainCollectedMethod] = []
    for file in files where !file.relativePath.hasSuffix("KoDelegates.swift") {
      let tree = KoSyntaxParser.parse(file: file)
      methods.append(
        contentsOf: KoCallChainMethodCollector(file: file.relativePath).collect(tree: tree)
      )
    }

    let eligible = methods.filter { KoCallChainEligibility.isEligibleParent($0) }
    print("KoAst call-chain: eligible_methods=\(eligible.count)")

    let reservedNames = KoVoidMergeMethodNameIndex.collectKoMethodNames(in: files)
    let planner = KoCallChainPlanner(seed: seed, config: config, reservedMethodNames: reservedNames)
    let planResult = planner.build(from: methods)

    var fileTexts: [String: String] = [:]
    for file in files {
      fileTexts[file.relativePath] = file.text
    }

    let plansByFile = Dictionary(grouping: planResult.plans, by: \.file)
    for file in files {
      guard let plans = plansByFile[file.relativePath], !plans.isEmpty else { continue }
      if let updated = KoCallChainDeclRewriter.rewrite(
        source: fileTexts[file.relativePath] ?? file.text,
        plans: plans,
        fileName: file.relativePath
      ) {
        fileTexts[file.relativePath] = updated
      }
    }

    let originalSources = Dictionary(uniqueKeysWithValues: files.map { ($0.relativePath, $0.text) })
    try KoCallChainSemanticValidator.validate(
      originalSources: originalSources,
      fileTexts: fileTexts,
      plans: planResult.plans
    )

    var modifiedFiles = 0
    var writtenFiles = 0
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

    return KoCallChainTransformReport(
      seedLabel: seedLabel,
      seedValue: seed,
      dryRun: !inPlace,
      eligibleTotal: planResult.eligibleTotal,
      pickedTotal: planResult.pickedTotal,
      extractedChains: planResult.plans.count,
      modifiedFiles: modifiedFiles,
      writtenFiles: writtenFiles
    )
  }
}
