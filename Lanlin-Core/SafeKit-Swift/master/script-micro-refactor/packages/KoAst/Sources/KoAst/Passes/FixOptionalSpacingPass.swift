import Foundation

struct FixOptionalSpacingPass {
    func run(paths: [URL]) throws -> (modifiedFiles: Int, writtenFiles: Int) {
        let outputPaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        let files = try KoSourceFile.collectSwiftFiles(at: outputPaths)
        var modifiedFiles = 0
        var writtenFiles = 0
        for file in files {
            let repaired = KoSwiftSourceFormatter.formatRunnerBaseline(file.text)
            guard repaired != file.text else { continue }
            modifiedFiles += 1
            try repaired.write(to: file.url, atomically: true, encoding: .utf8)
            writtenFiles += 1
        }
        return (modifiedFiles, writtenFiles)
    }
}
