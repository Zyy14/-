import Foundation

/// 目标 iOS 工程根目录（`-p` / `KO_AST_PROJECT_ROOT`）。可为 Flutter `…/ios` 或原生工程根（如 `Keeper`），不要求存在 `Runner/`。
enum KoProjectPaths {
    private static let projectRootEnvKey = "KO_AST_PROJECT_ROOT"

    /// Core 外「壳」调用点：`ko_loginRootViewController(`（含 `KoKernel.ko_shared.ko_loginRootViewController()` 与 regroup 后形态）。
    private static let loginRootCallNeedle = "ko_loginRootViewController("

    static func packageRoot() -> URL {
        URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
    }

    static func projectRoot() -> URL {
        if let configured = configuredProjectRoot() {
            return configured
        }
        return legacyProjectRootFromPackageLayout()
    }

    static func configuredProjectRoot() -> URL? {
        guard
            let raw = ProcessInfo.processInfo.environment[projectRootEnvKey]?
                .trimmingCharacters(in: .whitespacesAndNewlines),
            !raw.isEmpty
        else {
            return nil
        }
        return URL(fileURLWithPath: raw, isDirectory: true).standardizedFileURL
    }

    static func legacyProjectRootFromPackageLayout() -> URL {
        packageRoot()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
    }

    /// 工程内含 Ko*.swift 最多的 `**/Core`；找不到则回退常见布局，再不行用工程根。
    static func coreOutputDirectory() -> URL {
        if let discovered = discoverCoreDirectory() {
            return discovered
        }
        let root = projectRoot()
        let fallbacks = [
            root.appendingPathComponent("Runner/src/Core", isDirectory: true),
            root.appendingPathComponent("src/Core", isDirectory: true),
        ]
        for url in fallbacks where FileManager.default.fileExists(atPath: url.path) {
            return url
        }
        return root
    }

    /// Core 的上级目录（如 `Runner/src` / `Keeper/src`），用于默认扫描与 restore。
    static func runnerSourceRoot() -> URL {
        let core = coreOutputDirectory()
        if core.standardizedFileURL.path == projectRoot().standardizedFileURL.path {
            return core
        }
        return core.deletingLastPathComponent()
    }

    /// 默认变换输入：源码树 + Core 外含 `ko_loginRootViewController(` 的壳文件。
    static func defaultSourceURLs() -> [URL] {
        var urls: [URL] = [runnerSourceRoot()]
        urls.append(contentsOf: discoverExternalLoginRootCallerURLs())
        return uniqueExistingURLs(urls)
    }

    /// 在工程内（排除 Core / Pods 等）查找调用了 `ko_loginRootViewController(` 的 Swift 文件。
    static func discoverExternalLoginRootCallerURLs() -> [URL] {
        let root = projectRoot()
        let corePath = coreOutputDirectory().standardizedFileURL.path
        var found: [URL] = []
        scanSwiftFiles(in: root, maxDepth: 6) { url in
            let path = url.standardizedFileURL.path
            if path == corePath || path.hasPrefix(corePath + "/") { return }
            if shouldSkipExternalScanPath(path) { return }
            guard let text = try? String(contentsOf: url, encoding: .utf8) else { return }
            guard text.contains(loginRootCallNeedle) else { return }
            if text.contains("func ko_loginRootViewController") { return }
            found.append(url.standardizedFileURL)
        }
        return uniqueExistingURLs(found)
    }

    static func relativePath(fromProjectRoot url: URL) -> String {
        let rootPath = projectRoot().standardizedFileURL.path
        let filePath = url.standardizedFileURL.path
        let prefix = rootPath + "/"
        if filePath.hasPrefix(prefix) {
            return String(filePath.dropFirst(prefix.count))
        }
        return url.lastPathComponent
    }

    static func projectFile() -> URL {
        let root = projectRoot()
        if let entries = try? FileManager.default.contentsOfDirectory(
            at: root,
            includingPropertiesForKeys: [.isDirectoryKey],
            options: [.skipsHiddenFiles]
        ) {
            for entry in entries where entry.pathExtension == "xcodeproj" {
                let pbx = entry.appendingPathComponent("project.pbxproj", isDirectory: false)
                if FileManager.default.fileExists(atPath: pbx.path) {
                    return pbx
                }
            }
        }
        var found: URL?
        scanForPbxproj(in: root, depth: 0, maxDepth: 2, found: &found)
        if let found { return found }
        return root.appendingPathComponent("Runner.xcodeproj/project.pbxproj", isDirectory: false)
    }

    // MARK: - Private

    private static func discoverCoreDirectory() -> URL? {
        let root = projectRoot()
        var best: (url: URL, count: Int)?
        scanCoreDirectories(in: root, depth: 0, maxDepth: 5) { core in
            let koCount = countKoSwiftFiles(in: core)
            guard koCount > 0 else { return }
            if best == nil || koCount > best!.count {
                best = (core, koCount)
            }
        }
        return best?.url
    }

    private static func scanCoreDirectories(
        in directory: URL,
        depth: Int,
        maxDepth: Int,
        visit: (URL) -> Void
    ) {
        guard depth <= maxDepth else { return }
        guard let entries = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: [.isDirectoryKey],
            options: [.skipsHiddenFiles]
        ) else {
            return
        }
        for entry in entries {
            let name = entry.lastPathComponent
            guard (try? entry.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true else {
                continue
            }
            if skipDirNames.contains(name) || name.hasPrefix("ref_") { continue }
            if name == "Core" {
                visit(entry)
                continue
            }
            scanCoreDirectories(in: entry, depth: depth + 1, maxDepth: maxDepth, visit: visit)
        }
    }

    private static func scanForPbxproj(in directory: URL, depth: Int, maxDepth: Int, found: inout URL?) {
        guard found == nil, depth <= maxDepth else { return }
        guard let entries = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: [.isDirectoryKey],
            options: [.skipsHiddenFiles]
        ) else {
            return
        }
        for entry in entries {
            let name = entry.lastPathComponent
            if entry.pathExtension == "xcodeproj" {
                let pbx = entry.appendingPathComponent("project.pbxproj", isDirectory: false)
                if FileManager.default.fileExists(atPath: pbx.path) {
                    found = pbx
                    return
                }
            }
            guard (try? entry.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true else {
                continue
            }
            if skipDirNames.contains(name) { continue }
            scanForPbxproj(in: entry, depth: depth + 1, maxDepth: maxDepth, found: &found)
        }
    }

    private static func countKoSwiftFiles(in directory: URL) -> Int {
        guard let entries = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil,
            options: [.skipsHiddenFiles]
        ) else {
            return 0
        }
        return entries.filter {
            $0.pathExtension == "swift" && $0.lastPathComponent.hasPrefix("Ko")
        }.count
    }

    private static let skipDirNames: Set<String> = [
        "Pods", "DerivedData", ".build", "build", "Carthage",
        "Flutter", ".git", "vendor",
    ]

    private static func shouldSkipExternalScanPath(_ path: String) -> Bool {
        if path.contains("/Pods/") || path.contains("/DerivedData/") { return true }
        if path.contains("/.build/") || path.contains("/Carthage/") { return true }
        if path.contains("/Flutter/") { return true }
        if path.contains("/ref_") { return true }
        return false
    }

    private static func scanSwiftFiles(in directory: URL, maxDepth: Int, visit: (URL) -> Void) {
        scanSwiftFiles(in: directory, depth: 0, maxDepth: maxDepth, visit: visit)
    }

    private static func scanSwiftFiles(
        in directory: URL,
        depth: Int,
        maxDepth: Int,
        visit: (URL) -> Void
    ) {
        guard depth <= maxDepth else { return }
        guard let entries = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: [.isDirectoryKey, .isRegularFileKey],
            options: [.skipsHiddenFiles]
        ) else {
            return
        }
        for entry in entries {
            let name = entry.lastPathComponent
            let values = try? entry.resourceValues(forKeys: [.isDirectoryKey, .isRegularFileKey])
            if values?.isDirectory == true {
                if skipDirNames.contains(name) { continue }
                if name.hasPrefix("ref_") { continue }
                if name == "Core" { continue }
                scanSwiftFiles(in: entry, depth: depth + 1, maxDepth: maxDepth, visit: visit)
                continue
            }
            guard values?.isRegularFile == true, entry.pathExtension == "swift" else { continue }
            visit(entry)
        }
    }

    private static func uniqueExistingURLs(_ urls: [URL]) -> [URL] {
        var seen = Set<String>()
        var out: [URL] = []
        for url in urls {
            let path = url.standardizedFileURL.path
            guard FileManager.default.fileExists(atPath: path) else { continue }
            guard seen.insert(path).inserted else { continue }
            out.append(url.standardizedFileURL)
        }
        return out
    }
}
