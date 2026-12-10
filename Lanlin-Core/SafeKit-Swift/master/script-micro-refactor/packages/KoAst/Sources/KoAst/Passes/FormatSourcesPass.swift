import Foundation

/// 提交前对 Runner 做 baseline 修补（见 `KoSwiftSourceFormatter.formatRunnerBaseline`）。
struct FormatSourcesPass {
    func run(paths: [URL]) throws -> (modifiedFiles: Int, totalFiles: Int) {
        let outputPaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        let files = try KoSourceFile.collectSwiftFiles(at: outputPaths)
        var modifiedFiles = 0
        for file in files {
            let formatted = KoSwiftSourceFormatter.formatRunnerBaseline(file.text)
            guard formatted != file.text else { continue }
            try formatted.write(to: file.url, atomically: true, encoding: .utf8)
            modifiedFiles += 1
        }
        return (modifiedFiles, files.count)
    }
}
