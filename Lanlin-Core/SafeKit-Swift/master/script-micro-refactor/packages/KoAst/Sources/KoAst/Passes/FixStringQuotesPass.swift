import Foundation

/// 拆分含嵌入转义引号的字符串字面量，使 `"\""` 不与其它字符同处一个 literal。
struct FixStringQuotesPass {
    func run(paths: [URL]) throws -> (modifiedFiles: Int, writtenFiles: Int) {
        let outputPaths = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        let files = try KoSourceFile.collectSwiftFiles(at: outputPaths)
        var modifiedFiles = 0
        var writtenFiles = 0
        for file in files {
            let repaired = KoStringEscapedQuoteSplitter.rewrite(file.text)
            guard repaired != file.text else { continue }
            modifiedFiles += 1
            try repaired.write(to: file.url, atomically: true, encoding: .utf8)
            writtenFiles += 1
        }
        return (modifiedFiles, writtenFiles)
    }
}
