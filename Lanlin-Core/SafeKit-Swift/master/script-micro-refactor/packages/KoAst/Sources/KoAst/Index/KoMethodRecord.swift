import Foundation

struct KoMethodRecord: Hashable {
    let file: String
    let name: String
    let line: Int
    let column: Int
    let isStatic: Bool
    let isPrivate: Bool
    let attributes: [String]
    let modifiers: [String]
    let parameterCount: Int
    let inExtension: Bool
    let extendedType: String?
    let hasSelectorReference: Bool
    let skipped: Bool
    let skipReason: String?

    var location: String { "\(file):\(line):\(column)" }
}

struct KoAnalysisReport {
    let files: [KoFileReport]

    var totalFiles: Int { files.count }
    var totalMethods: Int { files.reduce(0) { $0 + $1.methods.count } }
    var transformableMethods: Int { files.reduce(0) { $0 + $1.transformableCount } }
    var skippedMethods: Int { totalMethods - transformableMethods }

    func summaryText() -> String {
        var lines: [String] = []
        lines.append("KoAst analyze report")
        lines.append("files=\(totalFiles) methods=\(totalMethods) transformable=\(transformableMethods) skipped=\(skippedMethods)")
        lines.append("")
        for file in files.sorted(by: { $0.path < $1.path }) {
            lines.append("[\(file.path)] methods=\(file.methods.count) transformable=\(file.transformableCount)")
            for method in file.methods.sorted(by: { $0.line < $1.line }) {
                let flag = method.skipped ? "SKIP" : "OK  "
                let reason = method.skipReason.map { " (\($0))" } ?? ""
                lines.append("  \(flag) \(method.name) @ \(method.line)\(reason)")
            }
            lines.append("")
        }
        return lines.joined(separator: "\n")
    }
}

struct KoFileReport {
    let path: String
    let methods: [KoMethodRecord]

    var transformableCount: Int { methods.filter { !$0.skipped }.count }
}
