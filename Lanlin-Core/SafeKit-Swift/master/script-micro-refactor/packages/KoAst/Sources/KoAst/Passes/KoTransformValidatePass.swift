import Foundation

struct KoTransformValidatePass {
    func run(paths: [URL]) throws -> [KoTransformValidator.Issue] {
        let roots = paths.isEmpty ? KoSourceFile.defaultSourceURLs() : paths
        let files = try KoSourceFile.collectSwiftFiles(at: roots)
        return KoTransformValidator.validate(files: files)
    }
}

enum KoTransformValidateError: Error, CustomStringConvertible {
    case violations([KoTransformValidator.Issue])

    var description: String {
        switch self {
        case .violations(let issues):
            let lines = issues.prefix(20).map(\.description).joined(separator: "\n")
            let more = issues.count > 20 ? "\n... and \(issues.count - 20) more" : ""
            return "KoAst validate: \(issues.count) violation(s)\n\(lines)\(more)"
        }
    }
}
