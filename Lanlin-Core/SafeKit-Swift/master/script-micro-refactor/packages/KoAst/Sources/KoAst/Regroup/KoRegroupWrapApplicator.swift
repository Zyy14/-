import Foundation

enum KoRegroupWrapApplicator {
    static func apply(
        directory: URL,
        classes: [KoRegroupClassPlan],
        touchedURLs: inout Set<URL>
    ) throws -> Int {
        let byFile = Dictionary(grouping: classes, by: \.fileName)
        var modified = 0

        for (fileName, fileClasses) in byFile.sorted(by: { $0.key < $1.key }) {
            let url = directory.appendingPathComponent(fileName)
            guard FileManager.default.fileExists(atPath: url.path) else { continue }
            var source = try String(contentsOf: url, encoding: .utf8)
            let original = source

            let ordered = fileClasses.sorted { lhs, rhs in
                let lPos = KoRegroupTypeBlockExtractor.declarationStart(source: source, typeName: lhs.className)
                let rPos = KoRegroupTypeBlockExtractor.declarationStart(source: source, typeName: rhs.className)
                switch (lPos, rPos) {
                case let (l?, r?): return l < r
                case (.some, .none): return true
                case (.none, .some): return false
                case (.none, .none): return lhs.className < rhs.className
                }
            }

            for classPlan in ordered {
                for methodPlan in classPlan.methods where methodPlan.wrapStyle == .newWrapper {
                    if let updated = insertNewWrapper(
                        in: source,
                        typeName: classPlan.className,
                        methodPlan: methodPlan,
                        isStatic: classPlan.form == .staticMethods
                    ) {
                        source = updated
                    }
                }
            }

            if source != original {
                source = KoRegroupFormattingFixer.repair(source)
                try source.write(to: url, atomically: true, encoding: .utf8)
                touchedURLs.insert(url.standardizedFileURL)
                modified += 1
            }
        }
        return modified
    }

    private static func insertNewWrapper(
        in source: String,
        typeName: String,
        methodPlan: KoRegroupMethodPlan,
        isStatic: Bool
    ) -> String? {
        guard let blockRange = KoRegroupTypeBlockExtractor.blockRange(source: source, typeName: typeName) else {
            return nil
        }
        let originalName = methodPlan.method.name
        let wrapperName = KoRegroupWrapNaming.wrapperName(for: originalName)
        var block = String(source[blockRange])
        guard block.contains("func \(originalName)") else { return nil }
        guard !block.contains("func \(wrapperName)") else { return nil }

        guard let insertAt = functionRange(in: block, methodName: originalName)?.lowerBound else {
            return nil
        }

        let newLines = KoRegroupGenerator.generateNewWrapperMethodLines(
            methodPlan: methodPlan,
            isStatic: isStatic
        )
        block.insert(contentsOf: newLines.joined(separator: "\n") + "\n", at: insertAt)

        var result = source
        result.replaceSubrange(blockRange, with: block)
        return result
    }

    private static func functionRange(in block: String, methodName: String) -> Range<String.Index>? {
        let markers = [
            "    @objc func \(methodName)",
            "    func \(methodName)",
            "    static func \(methodName)",
            "    @objc static func \(methodName)",
        ]
        guard let start = markers.compactMap({ block.range(of: $0) }).first else { return nil }
        guard let open = block[start.lowerBound...].firstIndex(of: "{") else { return nil }
        guard let close = KoRegroupTypeBlockExtractor.findMatchingCloseBrace(in: block, open: open) else {
            return nil
        }
        var end = block.index(after: close)
        while end < block.endIndex, block[end].isWhitespace {
            end = block.index(after: end)
        }
        if end < block.endIndex, block[end] == "\n" {
            end = block.index(after: end)
        }
        return start.lowerBound..<end
    }
}
