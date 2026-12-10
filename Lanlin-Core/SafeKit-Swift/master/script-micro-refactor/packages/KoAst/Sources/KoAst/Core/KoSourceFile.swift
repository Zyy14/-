import Foundation

struct KoSourceFile: Hashable {
    let url: URL
    let relativePath: String
    let text: String

    static func load(from url: URL, root: URL? = nil) throws -> KoSourceFile {
        let text = try String(contentsOf: url, encoding: .utf8)
        let relative: String
        if let root {
            relative = url.path.replacingOccurrences(of: root.path + "/", with: "")
        } else {
            relative = url.lastPathComponent
        }
        return KoSourceFile(url: url, relativePath: relative, text: text)
    }

    static func collectSwiftFiles(at paths: [URL]) throws -> [KoSourceFile] {
        var files: [URL] = []
        for path in paths {
            var isDir: ObjCBool = false
            guard FileManager.default.fileExists(atPath: path.path, isDirectory: &isDir) else {
                continue
            }
            if isDir.boolValue {
                files.append(contentsOf: try enumerateSwiftFiles(in: path))
            } else if path.pathExtension == "swift" {
                files.append(path)
            }
        }

        let root = commonRoot(for: files) ?? files.first?.deletingLastPathComponent()
        return try files.sorted { $0.path < $1.path }.map { try load(from: $0, root: root) }
    }

    static func defaultSourceURLs() -> [URL] {
        KoProjectPaths.defaultSourceURLs()
    }

    private static func enumerateSwiftFiles(in directory: URL) throws -> [URL] {
        let keys: [URLResourceKey] = [.isRegularFileKey]
        guard let enumerator = FileManager.default.enumerator(
            at: directory,
            includingPropertiesForKeys: keys
        ) else {
            return []
        }

        var results: [URL] = []
        for case let fileURL as URL in enumerator {
            if fileURL.pathExtension == "swift" {
                results.append(fileURL)
            }
        }
        return results
    }

    private static func commonRoot(for urls: [URL]) -> URL? {
        guard let first = urls.first else { return nil }
        let parts = first.deletingLastPathComponent().pathComponents
        for count in stride(from: parts.count, through: 1, by: -1) {
            let candidate = URL(fileURLWithPath: parts.prefix(count).joined(separator: "/"))
            if urls.allSatisfy({ $0.path.hasPrefix(candidate.path) }) {
                return candidate
            }
        }
        return first.deletingLastPathComponent()
    }
}
