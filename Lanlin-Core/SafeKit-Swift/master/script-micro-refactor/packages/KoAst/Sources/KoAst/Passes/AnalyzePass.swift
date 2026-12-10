import Foundation

struct AnalyzePass {
    let skipRules: KoSkipRules

    func run(paths: [URL]) throws -> KoAnalysisReport {
        let files = try KoSourceFile.collectSwiftFiles(at: paths)
        let reports = files.map { file -> KoFileReport in
            let tree = KoSyntaxParser.parse(file: file)
            let indexer = KoMethodIndexer(sourceFile: file, skipRules: skipRules, tree: tree)
            let methods = indexer.index(tree: tree)
            return KoFileReport(path: file.relativePath, methods: methods)
        }
        return KoAnalysisReport(files: reports)
    }
}
