import Foundation

struct VoidMergeTransformPass {
  let seed: UInt64
  let seedLabel: String
  let inPlace: Bool
  let config: KoVoidMergeTransformConfig

  init(
    seed: UInt64,
    seedLabel: String,
    inPlace: Bool = true,
    config: KoVoidMergeTransformConfig = KoAstConfig.shared.transformVoidMerge
  ) {
    self.seed = seed
    self.seedLabel = seedLabel
    self.inPlace = inPlace
    self.config = config
  }

  func run(paths: [URL]) throws -> KoVoidMergeTransformReport {
    let targetPaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
    let files = try KoSourceFile.collectSwiftFiles(at: targetPaths)

    var methods: [KoVoidMergeCollectedMethod] = []
    for file in files where !file.relativePath.hasSuffix("KoDelegates.swift") {
      let tree = KoSyntaxParser.parse(file: file)
      methods.append(
        contentsOf: KoVoidMergeMethodCollector(file: file.relativePath, source: file.text).collect(tree: tree)
      )
    }

    let eligible = methods.filter { KoVoidMergeEligibility.isEligible($0) }
    print("KoAst void-merge: eligible_void_noarg_methods=\(eligible.count)")
    if eligible.count < 30,
       files.contains(where: { $0.relativePath.contains("KoR") && $0.relativePath.hasSuffix(".swift") })
    {
      print(
        "KoAst void-merge: warning: eligible count is low and KoR*.swift files are present; "
          + "restore ios/Runner/src from pre-refactor sources before running the pipeline."
      )
    }

    let reservedNames = KoVoidMergeMethodNameIndex.collectKoMethodNames(in: files)
    let planner = KoVoidMergePlanner(seed: seed, config: config, reservedMethodNames: reservedNames)
    let planResult = planner.build(from: methods)
    let catalog = KoVoidMergePlanCatalog.build(plans: planResult.plans)

    var fileTexts: [String: String] = [:]
    for file in files {
      fileTexts[file.relativePath] = file.text
    }

    for file in files {
      guard let updated = KoVoidMergeDeclRewriter.rewrite(
        source: file.text,
        plans: planResult.plans,
        fileName: file.relativePath
      ) else { continue }
      fileTexts[file.relativePath] = updated
    }

    for file in files {
      let current = fileTexts[file.relativePath] ?? file.text
      if let updated = KoVoidMergeCallRewriter.rewrite(
        source: current,
        catalog: catalog,
        fileName: file.relativePath
      ) {
        fileTexts[file.relativePath] = updated
      }
    }

    let originalSources = Dictionary(uniqueKeysWithValues: files.map { ($0.relativePath, $0.text) })
    KoVoidMergeImportSync.apply(plans: planResult.plans, fileTexts: &fileTexts, sources: originalSources)

    try KoVoidMergeValidator.validate(
      fileTexts: fileTexts,
      plans: planResult.plans,
      reservedNames: reservedNames
    )

    try KoVoidMergeSemanticValidator.validate(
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

    return KoVoidMergeTransformReport(
      seedLabel: seedLabel,
      seedValue: seed,
      dryRun: !inPlace,
      eligibleTotal: planResult.eligibleTotal,
      pickedTotal: planResult.pickedTotal,
      mergedGroups: planResult.mergedGroups,
      removedMethods: planResult.removedMethods,
      modifiedFiles: modifiedFiles,
      writtenFiles: writtenFiles
    )
  }
}
