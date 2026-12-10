import Foundation

struct KoRegroupPostPatchContext {
    let directory: URL
    let projectPath: URL
    let seed: UInt64
    let seedLabel: String
}

struct KoRegroupPostPatchResult {
    let name: String
    let createdFiles: [String]
    let deletedFiles: [String]
    let modifiedFiles: [String]
    /// hostFile -> scattered type names, for reporting
    let scatterAssignments: [String: [String]]
}

private enum KoRegroupPostPatchSource {
    static func extractImports(from source: String) -> Set<String> {
        Set(
            source.components(separatedBy: "\n").compactMap { line -> String? in
                let trimmed = line.trimmingCharacters(in: .whitespaces)
                if trimmed.hasPrefix("import ") || trimmed.hasPrefix("@preconcurrency import ") {
                    return trimmed
                }
                return nil
            }
        )
    }
}

enum KoRegroupPostPatchError: Error, CustomStringConvertible {
    case noHostFilesForDelegateScatter
    case noHostFilesForClassScatter

    var description: String {
        switch self {
        case .noHostFilesForDelegateScatter:
            return "scatter_ko_delegates: no eligible KoR*.swift host files to receive delegate extensions"
        case .noHostFilesForClassScatter:
            return "scatter_ko_classes: no eligible KoR*.swift host files to receive KoClasses types"
        }
    }
}

enum KoRegroupPostPatch: CaseIterable {
    case scatterKoDelegates
    case scatterKoClasses

    var name: String {
        switch self {
        case .scatterKoDelegates:
            return "scatter_ko_delegates"
        case .scatterKoClasses:
            return "scatter_ko_classes"
        }
    }

    func apply(context: KoRegroupPostPatchContext) throws -> KoRegroupPostPatchResult {
        switch self {
        case .scatterKoDelegates:
            return try KoRegroupScatterKoDelegatesPatch.apply(context: context)
        case .scatterKoClasses:
            return try KoRegroupScatterKoClassesPatch.apply(context: context)
        }
    }
}

enum KoRegroupPostPatchRunner {
    static func run(
        context: KoRegroupPostPatchContext,
        patches: [KoRegroupPostPatch] = KoRegroupPostPatch.allCases
    ) throws -> [KoRegroupPostPatchResult] {
        try patches.map { try $0.apply(context: context) }
    }
}

private enum KoRegroupPostPatchFileCleanup {
    static func removeSourceFile(_ url: URL, projectPath: URL) throws {
        if FileManager.default.fileExists(atPath: url.path) {
            try FileManager.default.removeItem(at: url)
        }
        try KoRegroupPBXWriter.removeFiles([url.lastPathComponent], projectPath: projectPath)
    }
}

enum KoRegroupScatterKoDelegatesPatch {
    private static let sourceFileName = "KoDelegates.swift"

    static func apply(context: KoRegroupPostPatchContext) throws -> KoRegroupPostPatchResult {
        let sourceURL = context.directory.appendingPathComponent(sourceFileName)
        guard FileManager.default.fileExists(atPath: sourceURL.path) else {
            return KoRegroupPostPatchResult(
                name: KoRegroupPostPatch.scatterKoDelegates.name,
                createdFiles: [],
                deletedFiles: [],
                modifiedFiles: [],
                scatterAssignments: [:]
            )
        }

        let source = try String(contentsOf: sourceURL, encoding: .utf8)
        let headerImports = KoRegroupPostPatchSource.extractImports(from: source)
        let extensions = extractExtensionBlocks(from: source)

        guard !extensions.isEmpty else {
            try KoRegroupPostPatchFileCleanup.removeSourceFile(sourceURL, projectPath: context.projectPath)
            return KoRegroupPostPatchResult(
                name: KoRegroupPostPatch.scatterKoDelegates.name,
                createdFiles: [],
                deletedFiles: [sourceFileName],
                modifiedFiles: [],
                scatterAssignments: [:]
            )
        }

        var hostFiles = KoRegroupFilePlacement.eligibleHostFiles(
            in: context.directory,
            excluding: [sourceFileName]
        )
        if hostFiles.isEmpty,
           FileManager.default.fileExists(
               atPath: context.directory.appendingPathComponent("KoKernel.swift").path
           ) {
            hostFiles = ["KoKernel.swift"]
        }
        guard !hostFiles.isEmpty else {
            throw KoRegroupPostPatchError.noHostFilesForDelegateScatter
        }

        var rng = KoSeededRNG(seed: context.seed ^ 0xDE1E6A7E)
        let chunks = randomExtensionChunks(extensions, rng: &rng)
        var scatterAssignments: [String: [String]] = [:]
        var modifiedFiles: [String] = []

        for chunk in chunks {
            guard let host = KoRegroupFilePlacement.pickHost(from: hostFiles, rng: &rng) else {
                throw KoRegroupPostPatchError.noHostFilesForDelegateScatter
            }
            let chunkImports = headerImports.union(chunk.reduce(into: Set<String>()) {
                $0.formUnion(inferImports(forExtensionText: $1))
            })
            let body = chunk.joined(separator: "\n\n")
            let protos = chunk.compactMap { protocolName(from: $0) }
            let hostURL = context.directory.appendingPathComponent(host)
            try KoRegroupFilePlacement.appendToFile(
                at: hostURL,
                imports: chunkImports,
                body: body
            )
            modifiedFiles.append(host)
            scatterAssignments[host, default: []].append(contentsOf: protos)
        }

        try KoRegroupPostPatchFileCleanup.removeSourceFile(sourceURL, projectPath: context.projectPath)

        return KoRegroupPostPatchResult(
            name: KoRegroupPostPatch.scatterKoDelegates.name,
            createdFiles: [],
            deletedFiles: [sourceFileName],
            modifiedFiles: Array(Set(modifiedFiles)).sorted(),
            scatterAssignments: scatterAssignments
        )
    }

    private static func randomExtensionChunks(_ extensions: [String], rng: inout KoSeededRNG) -> [[String]] {
        let shuffled = rng.shuffled(extensions)
        var chunks: [[String]] = []
        var index = 0
        while index < shuffled.count {
            let remaining = shuffled.count - index
            let size: Int
            if remaining == 1 {
                size = 1
            } else {
                size = rng.chance(50) ? 1 : 2
            }
            chunks.append(Array(shuffled[index..<index + size]))
            index += size
        }
        return chunks
    }

    private static func protocolName(from extensionBlock: String) -> String? {
        guard let line = extensionBlock.components(separatedBy: "\n").first else { return nil }
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        guard trimmed.hasPrefix("extension ") else { return nil }
        let tail = trimmed.dropFirst("extension ".count)
        guard let colon = tail.firstIndex(of: ":") else { return nil }
        let proto = tail[tail.index(after: colon)...]
            .split(separator: ",")
            .first
            .map { $0.trimmingCharacters(in: .whitespaces) } ?? ""
        return proto.trimmingCharacters(in: CharacterSet(charactersIn: "{"))
            .trimmingCharacters(in: .whitespaces)
    }

    private static func extractExtensionBlocks(from source: String) -> [String] {
        var blocks: [String] = []
        let lines = source.components(separatedBy: "\n")
        var index = 0
        while index < lines.count {
            let trimmed = lines[index].trimmingCharacters(in: .whitespaces)
            guard trimmed.hasPrefix("extension ") else {
                index += 1
                continue
            }

            var blockLines = [lines[index]]
            index += 1
            var depth = 0
            var started = false
            for ch in blockLines[0] {
                if ch == "{" { depth += 1; started = true }
                if ch == "}" { depth -= 1 }
            }
            while index < lines.count, !started || depth > 0 {
                blockLines.append(lines[index])
                for ch in lines[index] {
                    if ch == "{" { depth += 1; started = true }
                    if ch == "}" { depth -= 1 }
                }
                index += 1
            }
            let block = blockLines.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
            if !block.isEmpty {
                blocks.append(block)
            }
        }
        return blocks
    }

    private static func inferImports(forExtensionText text: String) -> Set<String> {
        let tokens = Set(
            text.split { !$0.isLetter && !$0.isNumber && $0 != "_" }.map(String.init)
        )
        return KoRegroupImportMap.imports(for: tokens)
    }
}

enum KoRegroupScatterKoClassesPatch {
    private static let sourceFileName = "KoClasses.swift"

    static func apply(context: KoRegroupPostPatchContext) throws -> KoRegroupPostPatchResult {
        let sourceURL = context.directory.appendingPathComponent(sourceFileName)
        guard FileManager.default.fileExists(atPath: sourceURL.path) else {
            return KoRegroupPostPatchResult(
                name: KoRegroupPostPatch.scatterKoClasses.name,
                createdFiles: [],
                deletedFiles: [],
                modifiedFiles: [],
                scatterAssignments: [:]
            )
        }

        let source = try String(contentsOf: sourceURL, encoding: .utf8)
        let headerImports = KoRegroupPostPatchSource.extractImports(from: source)
        let classes = extractTypeBlocks(from: source)

        guard !classes.isEmpty else {
            try KoRegroupPostPatchFileCleanup.removeSourceFile(sourceURL, projectPath: context.projectPath)
            return KoRegroupPostPatchResult(
                name: KoRegroupPostPatch.scatterKoClasses.name,
                createdFiles: [],
                deletedFiles: [sourceFileName],
                modifiedFiles: [],
                scatterAssignments: [:]
            )
        }

        var hostFiles = KoRegroupFilePlacement.eligibleHostFiles(
            in: context.directory,
            excluding: [sourceFileName]
        )
        if hostFiles.isEmpty,
           FileManager.default.fileExists(
               atPath: context.directory.appendingPathComponent("KoKernel.swift").path
           ) {
            hostFiles = ["KoKernel.swift"]
        }
        guard !hostFiles.isEmpty else {
            throw KoRegroupPostPatchError.noHostFilesForClassScatter
        }

        var rng = KoSeededRNG(seed: context.seed ^ 0xC1A55E50)
        let shuffledClasses = rng.shuffled(classes)
        var availableHosts = rng.shuffled(hostFiles)
        var scatterAssignments: [String: [String]] = [:]
        var modifiedFiles: [String] = []
        var declaredNames = KoRegroupFilePlacement.declaredTypeNames(
            in: context.directory,
            excluding: [sourceFileName]
        )

        for classBlock in shuffledClasses {
            guard let typeName = className(from: classBlock) else { continue }
            if declaredNames.contains(typeName) { continue }
            let host: String
            if !availableHosts.isEmpty {
                host = availableHosts.removeFirst()
            } else {
                guard let picked = KoRegroupFilePlacement.pickHost(from: hostFiles, rng: &rng) else {
                    throw KoRegroupPostPatchError.noHostFilesForClassScatter
                }
                host = picked
            }

            let classImports = importsForClass(classBlock, headerImports: headerImports)
            let hostURL = context.directory.appendingPathComponent(host)
            try KoRegroupFilePlacement.appendToFile(
                at: hostURL,
                imports: classImports,
                body: classBlock
            )
            declaredNames.insert(typeName)
            modifiedFiles.append(host)
            scatterAssignments[host, default: []].append(typeName)
        }

        try KoRegroupPostPatchFileCleanup.removeSourceFile(sourceURL, projectPath: context.projectPath)

        return KoRegroupPostPatchResult(
            name: KoRegroupPostPatch.scatterKoClasses.name,
            createdFiles: [],
            deletedFiles: [sourceFileName],
            modifiedFiles: Array(Set(modifiedFiles)).sorted(),
            scatterAssignments: scatterAssignments
        )
    }

    private static func extractTypeBlocks(from source: String) -> [String] {
        var blocks: [String] = []
        let lines = source.components(separatedBy: "\n")
        var index = 0
        while index < lines.count {
            let trimmed = lines[index].trimmingCharacters(in: .whitespaces)
            guard trimmed.hasPrefix("class ")
                || trimmed.hasPrefix("struct ")
                || trimmed.hasPrefix("enum ") else {
                index += 1
                continue
            }

            var blockLines = [lines[index]]
            index += 1
            var depth = 0
            var started = false
            for ch in blockLines[0] {
                if ch == "{" { depth += 1; started = true }
                if ch == "}" { depth -= 1 }
            }
            while index < lines.count, !started || depth > 0 {
                blockLines.append(lines[index])
                for ch in lines[index] {
                    if ch == "{" { depth += 1; started = true }
                    if ch == "}" { depth -= 1 }
                }
                index += 1
            }
            let block = blockLines.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
            if !block.isEmpty {
                blocks.append(block)
            }
        }
        return blocks
    }

    private static func extractClassBlocks(from source: String) -> [String] {
        extractTypeBlocks(from: source).filter { $0.hasPrefix("class ") }
    }

    private static func className(from classBlock: String) -> String? {
        guard let line = classBlock.components(separatedBy: "\n").first else { return nil }
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        let prefix: String
        if trimmed.hasPrefix("final class ") {
            prefix = "final class "
        } else if trimmed.hasPrefix("class ") {
            prefix = "class "
        } else if trimmed.hasPrefix("struct ") {
            prefix = "struct "
        } else if trimmed.hasPrefix("enum ") {
            prefix = "enum "
        } else {
            return nil
        }
        let tail = trimmed.dropFirst(prefix.count)
        let name = tail.prefix(while: { $0 != " " && $0 != ":" && $0 != "{" })
        return name.isEmpty ? nil : String(name)
    }

    private static func importsForClass(_ classBlock: String, headerImports: Set<String>) -> Set<String> {
        let tokens = Set(
            classBlock.split { !$0.isLetter && !$0.isNumber && $0 != "_" }.map(String.init)
        )
        var result = KoRegroupImportMap.imports(for: tokens)
        for imp in headerImports {
            if imp.contains("WebKit"), classBlock.contains("WK") {
                result.insert(imp)
            }
            if imp.contains("UIKit"), tokens.contains("UIView") || tokens.contains("UILabel")
                || tokens.contains("UIColor") || tokens.contains("CALayer") {
                result.insert(imp)
            }
        }
        return result
    }
}
