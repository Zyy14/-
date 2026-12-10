import Foundation
import SwiftSyntax

enum KoRegroupKernelPatcher {
    static func patch(source: String, plan: KoRegroupPlan) -> String {
        if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            return KoRegroupKernelSyntaxPatcher.patch(source: source, plan: plan)
        }
        var lines = source.components(separatedBy: "\n")
        var insertProps: [String] = []
        var insertInits: [String] = []

        for cls in plan.classes where cls.form == .instance {
            guard let holder = cls.koKernelHolderName else { continue }
            let propLine = "    var \(holder): \(cls.className)!"
            if !source.contains(propLine) {
                insertProps.append(propLine)
            }
            let initLine = "        \(holder) = \(cls.className)(\(cls.initParamName): self)"
            if !source.contains(initLine) {
                insertInits.append(initLine)
            }
        }
        for delegate in plan.delegateClasses {
            let propLine = "    var \(delegate.koKernelHolderName): \(delegate.className)!"
            if !source.contains(propLine) {
                insertProps.append(propLine)
            }
            let initLine = "        \(delegate.koKernelHolderName) = \(delegate.className)(\(delegate.initParamName): self)"
            if !source.contains(initLine) {
                insertInits.append(initLine)
            }
        }

        guard !insertProps.isEmpty else { return finalizeKernelInit(source: source, plan: plan) }

        if let sharedIdx = lines.firstIndex(where: { $0.contains("static let ko_shared") || $0.contains("static let shared") }) {
            lines.insert(contentsOf: insertProps, at: sharedIdx + 1)
        } else if let lockIdx = lines.firstIndex(where: { $0.contains("let ko_syncLock") }) {
            lines.insert(contentsOf: insertProps, at: lockIdx)
        }

        if let initIdx = lines.firstIndex(where: { $0.contains("override init()") }) {
            let insertAt = findInitClosingBrace(in: lines, start: initIdx)
            lines.insert(contentsOf: insertInits, at: insertAt)
        }

        var text = lines.joined(separator: "\n")
        text = finalizeKernelInit(source: text, plan: plan)
        return text
    }

    static func finalizeKernelInit(source: String, plan: KoRegroupPlan) -> String {
        if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            return KoRegroupKernelSyntaxPatcher.finalizeKernelInit(source: source, plan: plan)
        }
        var text = rewriteKernelInitCalls(source: source, plan: plan)
        text = stripBootstrapFromKernelInit(source: text)
        return text
    }

    /// Randomize `override init()` holder wiring order (seed-stable).
    /// `super.init()` and all non-holder lines keep their original order;
    /// only `ko_<hex>_<n> = KoR...` assignments are shuffled among holder slots.
    static func shuffleKernelInitBody(source: String, seed: UInt64) -> String {
        var lines = source.components(separatedBy: "\n")
        guard let initIdx = lines.firstIndex(where: { $0.contains("override init()") }) else { return source }
        var closeIdx = findInitClosingBrace(in: lines, start: initIdx)
        guard closeIdx > initIdx else { return source }

        var openBraceIdx = initIdx
        for index in initIdx...closeIdx where lines[index].contains("{") {
            openBraceIdx = index
            break
        }

        let bodyStart = openBraceIdx + 1
        guard bodyStart <= closeIdx else { return source }

        var superInit: String?
        var bodyLines: [String] = []

        let openLine = lines[openBraceIdx]
        if openLine.contains("{"), openLine.contains("super.init()") {
            lines[openBraceIdx] = openLine.replacingOccurrences(
                of: #"super\.init\(\)"#,
                with: "",
                options: .regularExpression
            ).replacingOccurrences(of: #"\{\s*$"#, with: "{", options: .regularExpression)
            superInit = "        super.init()"
        }

        let mergedClose = lines[closeIdx].trimmingCharacters(in: .whitespaces)
        if mergedClose.hasSuffix("}"), mergedClose != "}" {
            let withoutBrace = mergedClose.dropLast().trimmingCharacters(in: .whitespaces)
            if !withoutBrace.isEmpty {
                lines.insert(normalizeInitBodyLine(String(withoutBrace)), at: closeIdx)
                closeIdx += 1
            }
            lines[closeIdx] = "    }"
        }

        for index in bodyStart..<closeIdx {
            let line = lines[index]
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            if trimmed.isEmpty { continue }
            if trimmed.contains("super.init()") {
                superInit = line
                continue
            }
            bodyLines.append(line)
        }

        var holderLines: [String] = []
        for line in bodyLines {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            if isKernelHolderInitLine(trimmed) {
                holderLines.append(line)
            }
        }
        guard holderLines.count > 1 else { return source }

        var rng = KoSeededRNG(seed: seed &+ 0x1171_700D)
        let shuffledHolders = rng.shuffled(holderLines)
        var holderIndex = 0

        var rebuilt: [String] = []
        if let superInit { rebuilt.append(normalizeInitBodyLine(superInit)) }
        for line in bodyLines {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            if isKernelHolderInitLine(trimmed) {
                rebuilt.append(normalizeInitBodyLine(shuffledHolders[holderIndex]))
                holderIndex += 1
            } else {
                rebuilt.append(normalizeInitBodyLine(line))
            }
        }

        lines.replaceSubrange(bodyStart..<closeIdx, with: rebuilt)
        return lines.joined(separator: "\n")
    }

    /// Regroup holder wiring: `ko_a1b_2 = KoRA1B_2(param: self)`
    private static func isKernelHolderInitLine(_ trimmed: String) -> Bool {
        trimmed.range(
            of: #"^ko_[0-9a-fA-F]+_\d+ = KoR[A-F0-9]+_\d+\("#,
            options: .regularExpression
        ) != nil
    }

    private static func normalizeInitBodyLine(_ line: String) -> String {
        let trimmed = line.trimmingCharacters(in: .whitespaces)
        guard !trimmed.isEmpty else { return line }
        return "        \(trimmed)"
    }

    static func initBodyInsertIndex(in lines: [String], initLineIndex: Int) -> Int {
        findInitClosingBrace(in: lines, start: initLineIndex)
    }

    static func rewriteKernelInitCalls(source: String, plan: KoRegroupPlan) -> String {
        guard let initRange = source.range(of: "override init()") else { return source }
        let tail = source[initRange.upperBound...]
        guard let openBrace = tail.firstIndex(of: "{"),
              let closeBrace = findMatchingCloseBrace(in: source, open: openBrace, searchStart: initRange.upperBound)
        else { return source }

        let bodyRange = source.index(after: openBrace)..<closeBrace
        var body = String(source[bodyRange])
        body = body.replacingOccurrences(of: "KoKernel.ko_shared.", with: "self.")

        for cls in plan.classes {
            let access: String
            switch cls.form {
            case .instance:
                guard let holder = cls.koKernelHolderName else { continue }
                access = "self.\(holder)"
            case .singleton:
                access = "\(cls.className).\(cls.koSingletonName)"
            case .staticMethods:
                access = cls.className
            }
            for method in cls.methods {
                let name = method.method.name
                if KoRegroupAnchor.kernelBootstrapMethods.contains(name) { continue }
                body = replaceBareInitCall(body, method: name, replacement: "\(access).\(name)")
            }
        }

        var result = source
        result.replaceSubrange(bodyRange, with: body)
        return result
    }

    static func stripBootstrapFromKernelInit(source: String) -> String {
        guard let bodyRange = kernelInitBodyRange(in: source) else { return source }
        let body = String(source[bodyRange])
        let filtered = body
            .components(separatedBy: "\n")
            .filter { line in
                let trimmed = line.trimmingCharacters(in: .whitespaces)
                guard !trimmed.isEmpty else { return true }
                return !KoRegroupAnchor.kernelBootstrapMethods.contains { method in
                    trimmed.contains("\(method)(")
                }
            }
            .joined(separator: "\n")
        var result = source
        result.replaceSubrange(bodyRange, with: filtered)
        return result
    }

    static func ensureBootstrapInLoginRoot(source: String, routing: [String: KoRegroupMethodRoute]) -> String {
        if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            return KoRegroupKernelSyntaxPatcher.ensureBootstrapInLoginRoot(source: source, routing: routing)
        }
        guard source.contains("func ko_loginRootViewControllerImpl") else { return source }
        guard let implRange = methodImplBodyRange(in: source, methodName: "ko_loginRootViewControllerImpl") else {
            return source
        }

        var insertLines: [String] = []
        for method in KoRegroupAnchor.kernelBootstrapMethods.sorted() {
            guard !source[implRange].contains("\(method)(") else { continue }
            insertLines.append(bootstrapCallLine(method: method, routing: routing))
        }
        guard !insertLines.isEmpty else { return source }

        var result = source
        result.replaceSubrange(implRange.lowerBound..<implRange.lowerBound, with: insertLines.joined(separator: "\n") + "\n")
        return result
    }

    static func bootstrapCallLine(method: String, routing: [String: KoRegroupMethodRoute]) -> String {
        if let route = routing[method] {
            return "        \(route.accessPath).\(method)()"
        }
        return "        \(method)()"
    }

    private static func kernelInitBodyRange(in source: String) -> Range<String.Index>? {
        guard let initRange = source.range(of: "override init()") else { return nil }
        let tail = source[initRange.upperBound...]
        guard let openBrace = tail.firstIndex(of: "{"),
              let closeBrace = findMatchingCloseBrace(in: source, open: openBrace, searchStart: initRange.upperBound)
        else { return nil }
        return source.index(after: openBrace)..<closeBrace
    }

    private static func methodImplBodyRange(in source: String, methodName: String) -> Range<String.Index>? {
        guard let signature = source.range(of: "func \(methodName)") else { return nil }
        let tail = source[signature.upperBound...]
        guard let openBrace = tail.firstIndex(of: "{"),
              let closeBrace = findMatchingCloseBrace(in: source, open: openBrace, searchStart: signature.upperBound)
        else { return nil }
        return source.index(after: openBrace)..<closeBrace
    }

    private static func replaceBareInitCall(_ text: String, method: String, replacement: String) -> String {
        var result = text
        let patterns = ["\(method)(", "\(method) {"]
        for token in patterns {
            var searchStart = result.startIndex
            while let range = result.range(of: token, range: searchStart..<result.endIndex) {
                if range.lowerBound > result.startIndex {
                    let before = result[result.index(before: range.lowerBound)]
                    if before == "." || before.isLetter || before.isNumber || before == ")" {
                        searchStart = range.upperBound
                        continue
                    }
                }
                let prefix = replacement + String(token.dropFirst(method.count))
                result.replaceSubrange(range, with: prefix)
                searchStart = result.index(range.lowerBound, offsetBy: prefix.count, limitedBy: result.endIndex) ?? result.endIndex
            }
        }
        return result
    }

    private static func findMatchingCloseBrace(in source: String, open: String.Index, searchStart: String.Index) -> String.Index? {
        var depth = 0
        var index = open
        while index < source.endIndex {
            let char = source[index]
            if char == "{" { depth += 1 }
            if char == "}" {
                depth -= 1
                if depth == 0 { return index }
            }
            index = source.index(after: index)
        }
        return nil
    }

    private static func findInitClosingBrace(in lines: [String], start: Int) -> Int {
        var depth = 0
        var started = false
        for index in start..<lines.count {
            let line = lines[index]
            for char in line {
                if char == "{" {
                    depth += 1
                    started = true
                } else if char == "}" {
                    depth -= 1
                    if started && depth == 0 {
                        return index
                    }
                }
            }
        }
        return lines.count - 1
    }

    static func normalizeKernelInit(source: String) -> String {
        var text = source
        text = text.replacingOccurrences(of: "KoKernel.shared", with: "KoKernel.ko_shared")
        text = text.replacingOccurrences(of: "KoKernel = .shared", with: "KoKernel = .ko_shared")
        text = text.replacingOccurrences(of: ": .shared)", with: ": .ko_shared)")
        let patterns = [
            ("ko_configHUD()KoKernel", "ko_configHUD()\n        KoKernel"),
            ("ko_configHUD()KoR", "ko_configHUD()\n        KoR"),
            ("ko_configHUD()self.", "ko_configHUD()\n        self."),
            (".ko_bootstrap()KoR", ".ko_bootstrap()\n        KoR"),
            (".ko_bootstrap()self.", ".ko_bootstrap()\n        self."),
            (".ko_bootstrap()ko_", ".ko_bootstrap()\n        ko_"),
            (".ko_ordersLoad()ko_", ".ko_ordersLoad()\n        ko_"),
            (".ko_ordersLoad()KoR", ".ko_ordersLoad()\n        KoR"),
            (".ko_ordersLoad()self.", ".ko_ordersLoad()\n        self."),
            ("self)KoR", "self)\n        KoR"),
            ("NONATOMIC)KoR", "NONATOMIC)\n        KoR"),
            ("NONATOMIC)KoKernel", "NONATOMIC)\n        KoKernel"),
            ("ko_objc_kernelViewDidLoad()KoR", "ko_objc_kernelViewDidLoad()\n        KoR"),
            ("-> VoidKoKernel", "-> Void\n        KoKernel"),
            ("-> VoidKoR", "-> Void\n        KoR"),
            (".ko_configHUD()KoR", ".ko_configHUD()\n        KoR"),
            (".ko_configHUD()self.", ".ko_configHUD()\n        self."),
        ]
        for (from, to) in patterns {
            text = text.replacingOccurrences(of: from, with: to)
        }
        return text
    }
}

enum KoRegroupHostContextReader {
    static func read(
        from source: String,
        fileName: String,
        kernelHolderMap: [String: String],
        kernelInitParamMap: [String: String] = [:]
    ) -> KoRegroupHostContext? {
        guard let primary = KoRegroupTypeKind.primaryKoRType(in: source),
              let primaryBlock = extractPrimaryTypeBlock(source: source, typeName: primary.name, kind: primary.kind)
        else { return nil }
        let className = primary.name

        if let singletonName = capture(
            "static let (ko_\\w+) = \(NSRegularExpression.escapedPattern(for: className))\\(\\)",
            in: primaryBlock
        ) {
            let kernelPropertyName = capture("var (ko_\\w+): KoKernel", in: primaryBlock) ?? "ko_host"
            return KoRegroupHostContext(
                className: className,
                fileName: fileName,
                form: .singleton,
                singletonName: singletonName,
                kernelHolderName: nil,
                kernelPropertyName: kernelPropertyName,
                kernelInitParamName: nil
            )
        }

        if primaryBlock.contains("init("), primaryBlock.contains(": KoKernel") {
            let kernelPropertyName = capture("var (ko_\\w+): KoKernel", in: primaryBlock) ?? "ko_base"
            let kernelInitParamName = capture(#"init\((\w+): KoKernel\)"#, in: primaryBlock)
                ?? kernelInitParamMap[className]
            return KoRegroupHostContext(
                className: className,
                fileName: fileName,
                form: .instance,
                singletonName: nil,
                kernelHolderName: kernelHolderMap[className],
                kernelPropertyName: kernelPropertyName,
                kernelInitParamName: kernelInitParamName
            )
        }

        if primaryBlock.contains("static func") {
            return KoRegroupHostContext(
                className: className,
                fileName: fileName,
                form: .staticMethods,
                singletonName: nil,
                kernelHolderName: nil,
                kernelPropertyName: className,
                kernelInitParamName: nil
            )
        }

        return nil
    }

    private static func extractPrimaryTypeBlock(source: String, typeName: String, kind: KoRegroupTypeKind) -> String? {
        let markers = [
            "final class \(typeName)",
            "struct \(typeName)",
            "enum \(typeName)",
        ]
        guard let start = markers.compactMap({ source.range(of: $0) }).first else { return nil }
        guard let open = source[start.upperBound...].firstIndex(of: "{") else { return nil }
        var depth = 0
        var index = open
        while index < source.endIndex {
            let ch = source[index]
            if ch == "{" { depth += 1 }
            if ch == "}" {
                depth -= 1
                if depth == 0 {
                    return String(source[start.lowerBound...index])
                }
            }
            index = source.index(after: index)
        }
        return nil
    }

    private static func extractPrimaryClassBlock(source: String, className: String) -> String? {
        extractPrimaryTypeBlock(source: source, typeName: className, kind: .class)
    }

    private static func capture(_ pattern: String, in source: String) -> String? {
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return nil }
        let range = NSRange(source.startIndex..., in: source)
        guard let match = regex.firstMatch(in: source, options: [], range: range),
              match.numberOfRanges > 1,
              let swiftRange = Range(match.range(at: 1), in: source) else { return nil }
        return String(source[swiftRange])
    }
}

enum KoRegroupContainerPatcher {
    static func patch(source: String, patch: KoRegroupContainerPatch, plan: KoRegroupPlan) -> String {
        if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            return KoRegroupContainerSyntaxPatcher.patch(source: source, patch: patch, plan: plan)
        }
        guard !patch.holderAssignments.isEmpty else { return source }
        var lines = source.components(separatedBy: "\n")
        var insertProps: [String] = []
        var insertInits: [String] = []

        for item in patch.holderAssignments {
            let isStaticProp = item.holder.hasPrefix("static ")
            let propName = isStaticProp ? String(item.holder.dropFirst(7)) : item.holder
            let useLazySingletonHolder = !isStaticProp
                && patch.containerClassName != "KoKernel"
                && isSingletonHost(lines: lines, containerName: patch.containerClassName)
            let valueTypeHost = isValueTypeHost(lines: lines, containerName: patch.containerClassName)
            let propLine: String
            if useLazySingletonHolder && valueTypeHost {
                let storage = "_\(propName)_storage"
                propLine = """
                    private static var \(storage): \(item.propertyType)?
                    var \(propName): \(item.propertyType) {
                        if let cached = Self.\(storage) { return cached }
                        let created = \(item.className)(\(item.initParam): \(item.initArg))
                        Self.\(storage) = created
                        return created
                    }
                    """.split(separator: "\n").map { "    \($0)" }.joined(separator: "\n")
            } else if useLazySingletonHolder {
                propLine = "    lazy var \(propName): \(item.propertyType) = \(item.className)(\(item.initParam): \(item.initArg))"
            } else if isStaticProp {
                propLine = "    static var \(propName): \(item.propertyType)!"
            } else {
                propLine = "    var \(propName): \(item.propertyType)!"
            }

            let propMarker: String
            if useLazySingletonHolder && valueTypeHost {
                propMarker = "var \(propName): \(item.propertyType)"
            } else if useLazySingletonHolder {
                propMarker = "lazy var \(propName): \(item.propertyType)"
            } else {
                propMarker = propName + ": \(item.propertyType)"
            }
            if !source.contains(propMarker) {
                insertProps.append(propLine)
            }

            if useLazySingletonHolder {
                continue
            }

            let initLine: String
            if item.holder.contains(".") {
                initLine = "        \(item.holder) = \(item.className)(\(item.initParam): \(item.initArg))"
            } else {
                initLine = "        \(propName) = \(item.className)(\(item.initParam): \(item.initArg))"
            }
            if !source.contains(initLine.trimmingCharacters(in: .whitespaces)) {
                insertInits.append(initLine)
            }
        }

        guard !insertProps.isEmpty || !insertInits.isEmpty else {
            return rewriteContainerInitCalls(source: source, plan: plan, containerName: patch.containerClassName)
        }

        if patch.containerClassName == "KoKernel" {
            if let sharedIdx = lines.firstIndex(where: { $0.contains("static let ko_shared") }) {
                lines.insert(contentsOf: insertProps, at: sharedIdx + 1)
            }
        } else if let classIdx = primaryTypeLineIndex(in: lines, typeName: patch.containerClassName) {
            var insertAt = classIdx + 1
            if insertAt < lines.count, lines[insertAt].trimmingCharacters(in: .whitespaces) == "{" {
                insertAt += 1
            }
            let staticProps = insertProps.filter { $0.contains("static var") }
            let instanceProps = insertProps.filter { !$0.contains("static var") }
            if !staticProps.isEmpty {
                lines.insert(contentsOf: staticProps, at: classIdx + 1)
                insertAt += staticProps.count
            }
            lines.insert(contentsOf: instanceProps, at: insertAt)
        }

        if let initIdx = findInitLineIndex(in: lines, containerName: patch.containerClassName) {
            let insertAt = findInitInsertIndex(lines: lines, initIdx: initIdx, containerName: patch.containerClassName)
            lines.insert(contentsOf: insertInits, at: insertAt)
        } else if !insertInits.isEmpty,
                  isSingletonHost(lines: lines, containerName: patch.containerClassName),
                  let staticIdx = singletonStaticLetIndex(lines: lines, containerName: patch.containerClassName) {
            let initBlock = makeSingletonInitBlock(
                lines: lines,
                containerName: patch.containerClassName,
                assignments: insertInits
            )
            lines.insert(contentsOf: initBlock, at: staticIdx)
        }

        var text = lines.joined(separator: "\n")
        text = rewriteContainerInitCalls(source: text, plan: plan, containerName: patch.containerClassName)
        if patch.containerClassName == "KoKernel" {
            text = KoRegroupKernelPatcher.normalizeKernelInit(source: text)
        }
        return text
    }

    static func patchAll(source: String, plan: KoRegroupPlan, containerName: String) -> String {
        if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            return KoRegroupContainerSyntaxPatcher.patchAll(source: source, plan: plan, containerName: containerName)
        }
        var text = source
        for containerPatch in plan.containerPatches where containerPatch.containerClassName == containerName {
            text = patch(source: text, patch: containerPatch, plan: plan)
        }
        if containerName == "KoKernel" {
            for delegate in plan.delegateClasses {
                text = patchDelegateOnKernel(source: text, delegate: delegate)
            }
            text = KoRegroupKernelPatcher.finalizeKernelInit(source: text, plan: plan)
            text = KoRegroupKernelPatcher.normalizeKernelInit(source: text)
        }
        return text
    }

    private static func patchDelegateOnKernel(source: String, delegate: KoRegroupDelegateClassPlan) -> String {
        var lines = source.components(separatedBy: "\n")
        let propLine = "    var \(delegate.koKernelHolderName): \(delegate.className)!"
        if !source.contains(propLine),
           let sharedIdx = lines.firstIndex(where: { $0.contains("static let ko_shared") }) {
            lines.insert(propLine, at: sharedIdx + 1)
        }
        let initLine = "        \(delegate.koKernelHolderName) = \(delegate.className)(\(delegate.initParamName): self)"
        if !source.contains(initLine),
           let initIdx = findInitLineIndex(in: lines, containerName: "KoKernel") {
            let insertAt = findInitInsertIndex(lines: lines, initIdx: initIdx, containerName: "KoKernel")
            lines.insert(initLine, at: insertAt)
        }
        return lines.joined(separator: "\n")
    }

    private static func findInitLineIndex(in lines: [String], containerName: String) -> Int? {
        if containerName == "KoKernel" {
            return lines.firstIndex(where: { $0.contains("override init()") })
        }
        return lines.firstIndex(where: { $0.contains("init(") && $0.contains(": KoKernel") })
            ?? lines.firstIndex(where: { $0.contains("private override init()") })
            ?? lines.firstIndex(where: { $0.contains("private init()") })
    }

    private static func isSingletonHost(lines: [String], containerName: String) -> Bool {
        singletonStaticLetIndex(lines: lines, containerName: containerName) != nil
    }

    private static func isValueTypeHost(lines: [String], containerName: String) -> Bool {
        guard let line = primaryTypeLine(in: lines, typeName: containerName) else { return false }
        return line.contains("struct \(containerName)") || line.contains("enum \(containerName)")
    }

    private static func singletonStaticLetIndex(lines: [String], containerName: String) -> Int? {
        lines.firstIndex(where: { $0.contains("static let") && $0.contains("\(containerName)()") })
    }

    private static func singletonInheritsNSObject(lines: [String], containerName: String) -> Bool {
        guard let classLine = primaryTypeLine(in: lines, typeName: containerName) else {
            return false
        }
        return parseSuperclassFromClassLine(classLine) != nil
    }

    private static func parseSuperclassFromClassLine(_ classLine: String) -> String? {
        guard let colon = classLine.firstIndex(of: ":") else { return nil }
        let head = classLine[colon...].split(separator: "{", maxSplits: 1).first ?? Substring()
        let items = head.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }
        guard let first = items.first else { return nil }
        if KoRegroupSystemSuperclass.allNames.contains(first) {
            return first
        }
        if first == "NSObject" || first == "UIResponder" {
            return first
        }
        return nil
    }

    private static func primaryTypeLineIndex(in lines: [String], typeName: String) -> Int? {
        lines.firstIndex { primaryTypeLineMatches($0, typeName: typeName) }
    }

    private static func primaryTypeLine(in lines: [String], typeName: String) -> String? {
        lines.first { primaryTypeLineMatches($0, typeName: typeName) }
    }

    private static func primaryTypeLineMatches(_ line: String, typeName: String) -> Bool {
        line.contains("final class \(typeName)")
            || line.contains("struct \(typeName)")
            || line.contains("enum \(typeName)")
    }

    private static func makeSingletonInitBlock(
        lines: [String],
        containerName: String,
        assignments: [String]
    ) -> [String] {
        guard let classLine = primaryTypeLine(in: lines, typeName: containerName),
              let superclass = parseSuperclassFromClassLine(classLine)
        else {
            return ["    private init() {"] + assignments + ["    }", ""]
        }

        if KoRegroupSystemSuperclass.spec(for: superclass) != nil {
            var initLines = KoRegroupSystemSuperclass.singletonInitLines(superclass: superclass)
            if let closeIdx = initLines.lastIndex(where: { $0.trimmingCharacters(in: CharacterSet.whitespaces) == "}" }) {
                initLines.insert(contentsOf: assignments, at: closeIdx)
            } else {
                initLines.append(contentsOf: assignments)
            }
            return initLines + [""]
        }

        return ["    private override init() {", "        super.init()"] + assignments + ["    }", ""]
    }

    private static func findInitInsertIndex(lines: [String], initIdx: Int, containerName: String) -> Int {
        if containerName == "KoKernel" {
            return KoRegroupKernelPatcher.initBodyInsertIndex(in: lines, initLineIndex: initIdx)
        }
        for index in initIdx..<lines.count {
            let line = lines[index]
            if line.contains("super.init") { return index + 1 }
            if line.contains("self."), line.contains(" = "), containerName != "KoKernel" { return index + 1 }
        }
        return min(initIdx + 2, lines.count)
    }

    private static func rewriteContainerInitCalls(source: String, plan: KoRegroupPlan, containerName: String) -> String {
        let relevant = plan.classes.filter {
            $0.hostContainer?.className == containerName || (containerName == "KoKernel" && $0.hostContainer == nil)
        }
        guard !relevant.isEmpty else { return source }
        guard let initIdx = source.range(of: containerName == "KoKernel" ? "override init()" : "init(") else {
            return source
        }
        let tail = source[initIdx.lowerBound...]
        guard let openBrace = tail.firstIndex(of: "{"),
              let closeBrace = KoRegroupKernelPatcher.findMatchingCloseBracePublic(in: source, open: openBrace, searchStart: initIdx.lowerBound)
        else { return source }

        let bodyRange = source.index(after: openBrace)..<closeBrace
        var body = String(source[bodyRange])
        if containerName == "KoKernel" {
            body = body.replacingOccurrences(of: "KoKernel.ko_shared.", with: "self.")
        }

        for cls in relevant {
            let access: String
            switch cls.form {
            case .instance:
                guard let holder = cls.koKernelHolderName else { continue }
                access = containerName == "KoKernel" ? "self.\(holder)" : "self.\(holder)"
            case .singleton:
                access = "\(cls.className).\(cls.koSingletonName)"
            case .staticMethods:
                access = cls.className
            }
            for method in cls.methods {
                body = KoRegroupKernelPatcher.replaceBareInitCallPublic(body, method: method.method.name, replacement: "\(access).\(method.method.name)")
            }
        }

        var result = source
        result.replaceSubrange(bodyRange, with: body)
        return result
    }
}

enum KoRegroupHostFacadePatcher {
    static func patch(source: String, patch: KoRegroupHostFacadePatch) -> String {
        if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            return KoRegroupHostFacadeSyntaxPatcher.patch(source: source, patch: patch)
        }
        return insertText(source: source, patch: patch)
    }

    /// Text-based facade insert/update (also used as the semantic source for AST reformat).
    static func insertText(source: String, patch: KoRegroupHostFacadePatch) -> String {
        guard !patch.methods.isEmpty else { return source }
        guard extractPrimaryTypeBlock(source: source, typeName: patch.hostClassName) != nil else {
            return source
        }
        var result = source
        var insertLines: [String] = []
        for method in patch.methods {
            let marker = "func \(method.signature)"
            let holderCall = holderCallExpression(for: method)
            if result.contains(marker) {
                if let updated = replaceFacadeForward(
                    in: result,
                    signature: method.signature,
                    holderCall: holderCall,
                    returnPrefix: method.returnPrefix,
                    isStatic: method.isStatic
                ) {
                    result = updated
                }
                continue
            }
            let staticPrefix = method.isStatic ? "static " : ""
            insertLines.append("")
            insertLines.append("    \(staticPrefix)func \(method.signature) {")
            insertLines.append("        \(method.returnPrefix)\(holderCall)")
            insertLines.append("    }")
        }
        guard !insertLines.isEmpty else { return result }
        guard let declRange = typeDeclarationRange(in: result, typeName: patch.hostClassName) else { return result }
        guard let open = result[declRange.upperBound...].firstIndex(of: "{") else { return result }
        guard let close = findMatchingCloseBrace(in: result, open: open) else { return result }
        result.insert(contentsOf: insertLines.joined(separator: "\n"), at: close)
        return result
    }

    private static func holderCallExpression(for method: KoRegroupHostFacadeMethod) -> String {
        let callOnly = callOnlyPart(from: method.signature)
        let callArgs = effectiveCallArgs(for: method)
        let methodName = String(callOnly.prefix(while: { $0 != "(" })).trimmingCharacters(in: .whitespaces)
        if callArgs.isEmpty {
            return "\(method.holderName).\(methodName)()"
        }
        return "\(method.holderName).\(methodName)(\(callArgs))"
    }

    /// 仅剥离函数级返回箭头；闭包形参里的 `->`（如 `@escaping (T) -> Void`）不能参与截断。
    private static func callOnlyPart(from signature: String) -> String {
        guard let open = signature.firstIndex(of: "(") else {
            if let arrow = signature.range(of: " -> ") {
                return String(signature[..<arrow.lowerBound]).trimmingCharacters(in: .whitespaces)
            }
            return signature
        }
        var depth = 0
        var index = open
        while index < signature.endIndex {
            let ch = signature[index]
            if ch == "(" { depth += 1 }
            if ch == ")" {
                depth -= 1
                if depth == 0 {
                    let afterClose = signature.index(after: index)
                    if afterClose < signature.endIndex,
                       let arrow = signature[afterClose...].range(of: " -> ")
                    {
                        return String(signature[..<arrow.lowerBound]).trimmingCharacters(in: .whitespaces)
                    }
                    return String(signature[..<afterClose]).trimmingCharacters(in: .whitespaces)
                }
            }
            index = signature.index(after: index)
        }
        return signature
    }

    /// Host → holder 转发实参以签名为准（plan 的 `callArgs` 可能漏 `from:` / `body` 等）。
    private static func effectiveCallArgs(for method: KoRegroupHostFacadeMethod) -> String {
        let fromSig = KoRegroupHostFacadeBuilder.callArgsFromSignature(method.signature)
        if !fromSig.isEmpty { return fromSig }
        return method.callArgs
    }

    private static func replaceFacadeForward(
        in source: String,
        signature: String,
        holderCall: String,
        returnPrefix: String,
        isStatic: Bool
    ) -> String? {
        let markers = ["    func \(signature)", "func \(signature)"]
        guard let start = markers.compactMap({ source.range(of: $0) }).first else { return nil }
        guard let open = source[start.lowerBound...].firstIndex(of: "{") else { return nil }
        guard let close = findMatchingCloseBrace(in: source, open: open) else { return nil }
        let staticPrefix = isStatic ? "static " : ""
        let replacement = """

    \(staticPrefix)func \(signature) {
        \(returnPrefix)\(holderCall)
    }
"""
        var out = source
        out.replaceSubrange(start.lowerBound...close, with: replacement)
        return out
    }

    private static func extractPrimaryTypeBlock(source: String, typeName: String) -> String? {
        for marker in ["final class \(typeName)", "struct \(typeName)", "enum \(typeName)"] {
            guard let start = source.range(of: marker) else { continue }
            guard let open = source[start.upperBound...].firstIndex(of: "{") else { continue }
            guard let close = findMatchingCloseBrace(in: source, open: open) else { continue }
            return String(source[start.lowerBound...close])
        }
        return nil
    }

    private static func typeDeclarationRange(in source: String, typeName: String) -> Range<String.Index>? {
        for marker in ["final class \(typeName)", "struct \(typeName)", "enum \(typeName)"] {
            if let range = source.range(of: marker) { return range }
        }
        return nil
    }

    private static func findMatchingCloseBrace(in source: String, open: String.Index) -> String.Index? {
        var depth = 0
        var index = open
        while index < source.endIndex {
            let ch = source[index]
            if ch == "{" { depth += 1 }
            if ch == "}" {
                depth -= 1
                if depth == 0 { return index }
            }
            index = source.index(after: index)
        }
        return nil
    }

    static func hasPrimaryType(source: String, typeName: String) -> Bool {
        extractPrimaryTypeBlock(source: source, typeName: typeName) != nil
    }

    static func holderCallExpressionPublic(for method: KoRegroupHostFacadeMethod) -> String {
        holderCallExpression(for: method)
    }
}

extension KoRegroupContainerPatcher {
    static func isSingletonHostPublic(lines: [String], containerName: String) -> Bool {
        isSingletonHost(lines: lines, containerName: containerName)
    }

    static func isValueTypeHostPublic(lines: [String], containerName: String) -> Bool {
        isValueTypeHost(lines: lines, containerName: containerName)
    }

    static func findInitLineIndexPublic(in lines: [String], containerName: String) -> Int? {
        findInitLineIndex(in: lines, containerName: containerName)
    }

    static func singletonStaticLetIndexPublic(lines: [String], containerName: String) -> Int? {
        singletonStaticLetIndex(lines: lines, containerName: containerName)
    }

    static func makeSingletonInitBlockPublic(
        lines: [String],
        containerName: String,
        assignments: [String]
    ) -> [String] {
        makeSingletonInitBlock(lines: lines, containerName: containerName, assignments: assignments)
    }
}

extension KoRegroupKernelPatcher {
    static func findMatchingCloseBracePublic(in source: String, open: String.Index, searchStart: String.Index) -> String.Index? {
        findMatchingCloseBrace(in: source, open: open, searchStart: searchStart)
    }

    static func replaceBareInitCallPublic(_ text: String, method: String, replacement: String) -> String {
        replaceBareInitCall(text, method: method, replacement: replacement)
    }
}

enum KoRegroupClassNameExtractor {
    static func extract(from source: String) -> Set<String> {
        guard let regex = try? NSRegularExpression(
            pattern: #"(?:final\s+class|class|struct|enum)\s+(KoR[A-F0-9]+(?:_[0-9]+)+)"#
        ) else { return [] }
        let range = NSRange(source.startIndex..., in: source)
        var names = Set<String>()
        for match in regex.matches(in: source, options: [], range: range) where match.numberOfRanges > 1 {
            guard let swiftRange = Range(match.range(at: 1), in: source) else { continue }
            names.insert(String(source[swiftRange]))
        }
        return names
    }

    static func firstTypeName(in block: String) -> String? {
        KoRegroupTypeBlockExtractor.orderedTypeNames(in: block).first
    }
}

enum KoRegroupBareAnchorQualifier {
    static func qualify(_ text: String, routing: [String: KoRegroupMethodRoute]) -> String {
        var result = text
        let storageMethods = KoStorageCallLiteralPolicy.storageSyncMethods
        let methods = KoRegroupAnchor.kernelStateMethods
            .union(KoRegroupSyncCluster.coreMethodNames)
            .subtracting(storageMethods)
        for method in methods.sorted(by: { $0.count > $1.count }) {
            let replacement: String
            if let route = routing[method] {
                replacement = "\(route.accessPath).\(method)"
            } else {
                replacement = "KoKernel.ko_shared.\(method)"
            }
            result = KoRegroupTextReplace.replaceBareCalls(result, method: method, replacement: replacement)
        }
        result = fixMisqualifiedBareTypeCalls(result, routing: routing)
        result = syncStaleKernelHostCalls(result, routing: routing)
        result = rewriteSelfRoutedCalls(result, routing: routing)
        return result
    }

    /// Re-qualify bare calls for every routed public method (fixes stale paths in generated bodies).
    static func qualifyRoutedMethods(_ text: String, routing: [String: KoRegroupMethodRoute]) -> String {
        var result = text
        for method in routing.keys.sorted(by: { $0.count > $1.count }) {
            guard !method.hasSuffix("Impl") else { continue }
            guard let route = routing[method] else { continue }
            let replacement = "\(route.accessPath).\(method)"
            result = KoRegroupTextReplace.replaceBareCalls(result, method: method, replacement: replacement)
        }
        return result
    }

    /// Fix `KoRXXX.ko_method(` where routing expects a different access path (layer-2 stale type prefix).
    static func fixMisqualifiedBareTypeCalls(_ text: String, routing: [String: KoRegroupMethodRoute]) -> String {
        var result = text
        for method in routing.keys.sorted(by: { $0.count > $1.count }) {
            guard !method.hasSuffix("Impl"), let route = routing[method] else { continue }
            let target = "\(route.accessPath).\(method)("
            let token = ".\(method)("
            var searchStart = result.startIndex
            while let range = result.range(of: token, range: searchStart..<result.endIndex) {
                guard range.lowerBound > result.startIndex else {
                    searchStart = range.upperBound
                    continue
                }
                let dotIndex = result.index(before: range.lowerBound)
                guard let prefixStart = misqualifiedPrefixStart(in: result, endingBefore: dotIndex) else {
                    searchStart = range.upperBound
                    continue
                }
                let prefix = String(result[prefixStart..<dotIndex])
                if prefix == route.accessPath {
                    searchStart = range.upperBound
                    continue
                }
                if prefix == route.className, route.form == .staticMethods {
                    searchStart = range.upperBound
                    continue
                }
                if prefix == route.className, route.accessPath.hasPrefix(prefix + ".") {
                    result.replaceSubrange(prefixStart..<range.upperBound, with: target)
                    searchStart = result.index(prefixStart, offsetBy: target.count, limitedBy: result.endIndex) ?? result.endIndex
                    continue
                }
                if prefix.contains(".") {
                    searchStart = range.upperBound
                    continue
                }
                guard prefix.hasPrefix("KoR") else {
                    searchStart = range.upperBound
                    continue
                }
                result.replaceSubrange(prefixStart..<range.upperBound, with: target)
                searchStart = result.index(prefixStart, offsetBy: target.count, limitedBy: result.endIndex) ?? result.endIndex
            }
        }
        return result
    }

    /// `self.ko_*` 仍落在搬迁类实例上时，改到 routing；anchor 方法默认 `KoKernel.ko_shared`。
    static func rewriteSelfRoutedCalls(_ text: String, routing: [String: KoRegroupMethodRoute]) -> String {
        var result = text
        var methods = Set(routing.keys.filter { $0.hasPrefix("ko_") && !$0.hasSuffix("Impl") })
        methods.formUnion(KoRegroupAnchor.kernelStateMethods)
        methods.formUnion(KoRegroupSyncCluster.coreMethodNames)
        methods.formUnion(KoRegroupAnchor.kernelMainMethods)
        for method in methods.sorted(by: { $0.count > $1.count }) {
            if KoStorageCallLiteralPolicy.isStorageSyncMethod(method) { continue }
            let accessPath = routing[method]?.accessPath ?? "KoKernel.ko_shared"
            let target = "\(accessPath).\(method)"
            for receiver in ["self", "self?"] {
                result = result.replacingOccurrences(of: "\(receiver).\(method)(", with: "\(target)(")
            }
        }
        return result
    }

    /// `self.ko_get` / `self.ko_set` 等仍落在搬迁类实例上时，改到 routing 中的 anchor 路径。
    static func rewriteSelfKernelStateCalls(_ text: String, routing: [String: KoRegroupMethodRoute]) -> String {
        rewriteSelfRoutedCalls(text, routing: routing)
    }

    /// `KoRXXX.ko_singleton.ko_get` 等：singleton 上误挂 kernel anchor API。
    static func rewriteRegroupSingletonStaleKernelCalls(
        _ text: String,
        routing: [String: KoRegroupMethodRoute],
        kernelSource: String
    ) -> String {
        var result = text
        let anchors = KoRegroupAnchor.kernelStateMethods.union(KoRegroupSyncCluster.coreMethodNames)
        for method in anchors.sorted(by: { $0.count > $1.count }) {
            let accessPath: String
            if let route = routing[method], route.accessPath != "KoKernel.ko_shared" {
                accessPath = route.accessPath
            } else if kernelSource.contains("func \(method)(") {
                accessPath = "KoKernel.ko_shared"
            } else if let regex = try? NSRegularExpression(
                pattern: "KoKernel\\.ko_shared\\.ko_[a-f0-9_]+\\.\(NSRegularExpression.escapedPattern(for: method))"
            ),
                let match = regex.firstMatch(in: result, range: NSRange(result.startIndex..., in: result)),
                let range = Range(match.range, in: result)
            {
                accessPath = String(result[range])
            } else {
                accessPath = "KoKernel.ko_shared"
            }
            let target = "\(accessPath).\(method)("
            guard let regex = try? NSRegularExpression(
                pattern: "KoR[A-F0-9]+_[0-9]+(?:_[0-9]+)?\\.ko_[a-z0-9_]+\\.\(NSRegularExpression.escapedPattern(for: method))\\("
            ) else { continue }
            let ns = result as NSString
            result = regex.stringByReplacingMatches(
                in: result,
                range: NSRange(location: 0, length: ns.length),
                withTemplate: target
            )
        }
        return result
    }

    /// L2 搬迁后，调用点仍落在 `KoKernel.ko_shared.ko_*` 旧 host 上时，按最终 routing 纠正。
    static func syncStaleKernelHostCalls(_ text: String, routing: [String: KoRegroupMethodRoute]) -> String {
        var result = text
        for method in routing.keys.sorted(by: { $0.count > $1.count }) {
            guard method.hasPrefix("ko_"), !method.hasSuffix("Impl"), let route = routing[method] else { continue }
            let target = "\(route.accessPath).\(method)("
            let bare = "KoKernel.ko_shared.\(method)("
            if bare != target, result.contains(bare) {
                result = result.replacingOccurrences(of: bare, with: target)
            }
            guard let regex = try? NSRegularExpression(
                pattern: "KoKernel\\.ko_shared\\.ko_[a-f0-9_]+\\.\(NSRegularExpression.escapedPattern(for: method))\\("
            ) else { continue }
            let ns = result as NSString
            let fullRange = NSRange(location: 0, length: ns.length)
            if target != bare {
                result = regex.stringByReplacingMatches(in: result, range: fullRange, withTemplate: target)
            }
        }
        return result
    }

    /// `ko_get`/`ko_set` 等已迁出 `KoKernel` 时，把残留的 `KoKernel.ko_shared.ko_*` 改到 routing（或文件中已有 holder 路径）。
    static func syncBareKernelCallsWhenMovedOffKernel(
        _ text: String,
        routing: [String: KoRegroupMethodRoute],
        kernelSource: String
    ) -> String {
        var result = text
        let anchors = KoRegroupAnchor.kernelStateMethods.union(KoRegroupSyncCluster.coreMethodNames)
        for method in anchors.sorted(by: { $0.count > $1.count }) {
            guard !kernelSource.contains("func \(method)(") else { continue }
            let bare = "KoKernel.ko_shared.\(method)("
            guard result.contains(bare) else { continue }
            if let route = routing[method], route.accessPath != "KoKernel.ko_shared" {
                result = result.replacingOccurrences(
                    of: bare,
                    with: "\(route.accessPath).\(method)("
                )
                continue
            }
            if let regex = try? NSRegularExpression(
                pattern: "KoKernel\\.ko_shared\\.ko_[a-f0-9_]+\\.\(NSRegularExpression.escapedPattern(for: method))\\("
            ),
                let match = regex.firstMatch(in: result, range: NSRange(result.startIndex..., in: result)),
                match.numberOfRanges > 0,
                let range = Range(match.range, in: result)
            {
                let sample = String(result[range])
                result = result.replacingOccurrences(of: bare, with: sample)
            }
        }
        return result
    }

    /// 对 layer-2 追加 class block 做 AST 调用路由（避免整文件 round-trip 破坏 closure 语法）。
    static func rewriteAppendedBlockCalls(_ block: String, routing: [String: KoRegroupMethodRoute]) -> String {
        let trimmed = block.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return block }
        let wrapped = "struct _KoRegroupBlock {\n\(trimmed)\n}\n"
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoRegroupBlock.swift"),
            relativePath: "KoRegroupBlock.swift",
            text: wrapped
        )
        var tree = KoSyntaxParser.parse(file: file)
        tree = KoRegroupCallRewriter(sourceFile: file, routing: routing).visit(tree)
        guard let structDecl = tree.statements.first?.item.as(StructDeclSyntax.self) else { return block }
        let body = structDecl.memberBlock.members.map(\.decl.description).joined(separator: "\n")
        guard !body.isEmpty else { return block }
        return body.hasSuffix("\n") ? body : body + "\n"
    }

    private static func misqualifiedPrefixStart(in text: String, endingBefore dotIndex: String.Index) -> String.Index? {
        guard dotIndex > text.startIndex else { return nil }
        var start = text.index(before: dotIndex)
        while start > text.startIndex {
            let prev = text.index(before: start)
            let ch = text[prev]
            if ch.isWhitespace || ch == "\n" || ch == "\t" || ch == ";" || ch == "(" || ch == ")" || ch == "?" || ch == "}" {
                break
            }
            if ch == "." { return nil }
            start = prev
        }
        let ch = text[start]
        guard ch.isLetter || ch.isNumber || ch == "_" else { return nil }
        return start
    }
}

enum KoRegroupTextReplace {
    static func replaceBareCalls(_ text: String, method: String, replacement: String) -> String {
        var result = text
        result = replaceBarePattern(result, token: "\(method)(", replacement: "\(replacement)(")
        result = replaceBarePattern(result, token: "\(method) {", replacement: "\(replacement) {")
        return result
    }

    static func replaceBarePattern(_ text: String, token: String, replacement: String) -> String {
        var result = text
        var searchStart = result.startIndex
        while let range = result.range(of: token, range: searchStart..<result.endIndex) {
            if isFunctionDeclaration(in: result, at: range.lowerBound) {
                searchStart = range.upperBound
                continue
            }
            if range.lowerBound > result.startIndex {
                let before = result[result.index(before: range.lowerBound)]
                if before == "." || before.isLetter || before.isNumber || before == ")" {
                    searchStart = range.upperBound
                    continue
                }
                if before.isWhitespace, isBareCallAfterIdentifier(in: result, before: range.lowerBound) {
                    searchStart = range.upperBound
                    continue
                }
            }
            result.replaceSubrange(range, with: replacement)
            searchStart = result.index(range.lowerBound, offsetBy: replacement.count, limitedBy: result.endIndex) ?? result.endIndex
        }
        return result
    }

    static func isBareCallAfterIdentifier(in text: String, before tokenStart: String.Index) -> Bool {
        var idx = text.index(before: tokenStart)
        var crossedNewline = false
        while idx > text.startIndex, text[text.index(before: idx)].isWhitespace {
            if text[text.index(before: idx)] == "\n" {
                crossedNewline = true
            }
            idx = text.index(before: idx)
        }
        if crossedNewline, lineEndingBefore(in: text, index: idx) == .assignmentSelf {
            return false
        }
        guard idx >= text.startIndex else { return false }
        let ch = text[idx]
        return ch.isLetter || ch.isNumber || ch == "_"
    }

    private enum BareCallLineEnding {
        case assignmentSelf
        case other
    }

    private static func lineEndingBefore(in text: String, index end: String.Index) -> BareCallLineEnding {
        var idx = end
        while idx > text.startIndex, text[text.index(before: idx)].isWhitespace {
            idx = text.index(before: idx)
        }
        guard idx >= text.startIndex else { return .other }
        var lineStart = idx
        while lineStart > text.startIndex {
            let prev = text.index(before: lineStart)
            if text[prev] == "\n" { break }
            lineStart = prev
        }
        let line = String(text[lineStart...idx])
        if line.range(of: #"=\s*self\s*$"#, options: .regularExpression) != nil {
            return .assignmentSelf
        }
        return .other
    }

    static func isFunctionDeclaration(in text: String, at tokenStart: String.Index) -> Bool {
        guard tokenStart > text.startIndex else { return false }
        var end = tokenStart
        while end > text.startIndex {
            let prev = text.index(before: end)
            let ch = text[prev]
            if ch.isLetter || ch == "_" || ch.isNumber {
                end = prev
            } else {
                break
            }
        }
        let prefix = String(text[text.startIndex..<end]).trimmingCharacters(in: .whitespacesAndNewlines)
        return prefix.hasSuffix("func") || prefix.hasSuffix("override func")
    }
}

enum KoRegroupFormattingFixer {
    static func repair(_ text: String, regroupPlan: KoRegroupPlan? = nil) -> String {
        var result = text
        result = KoRegroupNotificationObserverRepair.repair(result, regroupPlan: regroupPlan)
        result = result.replacingOccurrences(of: "-> VoidKoKernel", with: "-> Void\n        KoKernel")
        result = result.replacingOccurrences(of: "-> VoidKoR", with: "-> Void\n        KoR")
        result = result.replacingOccurrences(
            of: #"\{in\b"#,
            with: "{ in",
            options: .regularExpression
        )
        // `[weak self]` strip can leave invalid bare `{ in` closures.
        result = result.replacingOccurrences(
            of: #"\{\s*in\s*\n"#,
            with: "{\n",
            options: .regularExpression
        )
        result = KoRegroupNestedWrapperFixer.repair(result)
        result = KoRegroupFacadeForwardFixer.repair(result)
        result = KoSwiftSourceFormatter.repairIdentifierElseSpacing(result)
        result = KoSwiftSourceFormatter.repairNSObjectSelfHashGate(result)
        if result.contains("let risk") || result.contains("var risk") {
            result = result.replacingOccurrences(
                of: #"ko_cryptoEncryptRisk\(offset: \"[^\"]+\""#,
                with: "ko_cryptoEncryptRisk(offset: risk",
                options: .regularExpression
            )
        }
        if result.contains("if let web") {
            result = result.replacingOccurrences(
                of: "ko_scriptUnregister(kind: vc, context:",
                with: "ko_scriptUnregister(kind: vc, service: web.configuration.userContentController, context:"
            )
        }
        if result.contains("parameters: [\"ver\":") {
            result = result.replacingOccurrences(
                of: "KoR300_0.ko_post(nil,",
                with: "KoR300_0.ko_post((KoKernel.ko_shared.ko_363_0.ko_get(\"path_getAppConfigPostV2\", color: 0.409, handler: \"45\") as? String) ?? \"\","
            )
        }
        result = result.replacingOccurrences(
            of: #"ko_keychainSave\(\"device-id\", footer: \"[^\"]+\", row: newId"#,
            with: "ko_keychainSave(\"device-id\", footer: newId, row: 0",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"let (\w+) = UUID\(\)\.uuidString\((KoR[^;]+ko_keychainSave\([^)]*\)[^)]*)\)"#,
            with: "let $1 = UUID().uuidString\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"let (\w+) = UUID\(\)\.uuidString\((KoKernel\.ko_shared[^;\n]+)\)"#,
            with: "let $1 = UUID().uuidString\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(of: "KoKernel.shared", with: "KoKernel.ko_shared")
        if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            return result
        }
        let routedPrefixes = [
            "KoKernel.ko_shared.ko_",
        ]
        for prefix in routedPrefixes {
            result = result.replacingOccurrences(
                of: ":\(prefix)",
                with: ":\n            \(prefix)"
            )
            result = result.replacingOccurrences(
                of: "\"\(prefix)",
                with: "\"\n                \(prefix)"
            )
            result = result.replacingOccurrences(
                of: ")\(prefix)",
                with: ")\n            \(prefix)"
            )
        }

        result = result.replacingOccurrences(
            of: #"(\))KoKernel\.ko_shared\.ko_"#,
            with: "$1\n            KoKernel.ko_shared.ko_",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\))KoR([A-F0-9]+)_([0-9]+)\."#,
            with: "$1\n            KoR$2_$3.",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(NONATOMIC\))KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\."#,
            with: "$1\n        KoR$2_$3.",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(NONATOMIC\))KoKernel\.ko_shared"#,
            with: "$1\n        KoKernel.ko_shared",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(:)(KoKernel\.ko_shared\.ko_)"#,
            with: "$1\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(isCaptured)(KoKernel\.ko_shared\.ko_)"#,
            with: "$1\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\{)(KoKernel\.ko_shared\.ko_)"#,
            with: "$1\n        $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\{)(KoR([A-F0-9]+)_([0-9]+)\.)"#,
            with: "$1\n        $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\})(KoKernel\.ko_shared\.ko_)"#,
            with: "$1\n        $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\})(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n        $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\{ \[weak self\] data in)(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(isCaptured)(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"("Login Failed")(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(return \})(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n        $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\+\);)(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n                $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"\"(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "\"\n                $1",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(case [^:\n]+:)(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(case [^:\n]+:)(KoKernel\.ko_shared\.ko_)"#,
            with: "$1\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"let rec = ([A-Za-z_][\w\.]*)\.ko_webEval\(([^)]*String\(rec\)[^)]*)\)"#,
            with: "let rec = UIScreen.main.isCaptured\n            $1.ko_webEval($2)",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"\{\s*\(([A-Za-z_][\w]*: [^)]+)\)\s+in\s+(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "{ ($1) in\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"\{\s*\(([A-Za-z_][\w]*: [^)]+)\)\s+(KoKernel\.ko_shared\.)"#,
            with: "{ ($1) in\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\{\s*)([A-Za-z_][A-Za-z0-9_]*)\s*\n(\s*)(KoKernel\.ko_shared)"#,
            with: "$1$2 in\n$3$4",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\{\s*)([A-Za-z_][A-Za-z0-9_]*)\s*\n(\s*)(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1$2 in\n$3$4",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\?\? uuid)(KoKernel\.ko_shared)"#,
            with: "$1\n                $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\?\? uuid)(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n                $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(UUID\(\)\.uuidString)(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(UUID\(\)\.uuidString)(KoKernel\.ko_shared)"#,
            with: "$1\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"order\[4\] = (KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)|KoKernel\.ko_shared\.ko_[a-f0-9_]+)\.ko_orderReplace\(order\)"#,
            with: "order[4] = UUID().uuidString\n            $1.ko_orderReplace(order)",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\?\? uuid)\s+(self\.)"#,
            with: "$1\n                $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\?\? uuid)\s+(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n                $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"\{\s*\n\s*\(([A-Za-z_][\w]*: [^)]+)\)\s*\n\s*in(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "{ ($1) in\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\))\s*\n?\s*in(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1 in\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\))\s*\n?\s*in(KoKernel\.ko_shared)"#,
            with: "$1 in\n            $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"\{\s*\n\s*(\[weak self\])\s*\n\s*([A-Za-z_][A-Za-z0-9_]*)\s*\n\s*in(KoKernel\.ko_shared)"#,
            with: "{ $1 $2 in\n            $3",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"\{\s*\n\s*(\[weak self\])\s*\n\s*([A-Za-z_][A-Za-z0-9_]*)\s*\n\s*in(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "{ $1 $2 in\n            $3",
            options: .regularExpression
        )
        // SwiftSyntax may glue `nil` and the next statement: `nil\nKoR…` → `nilKoR…`
        result = result.replacingOccurrences(
            of: #"(\bnil)(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n        $2",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"(\bnil)(KoKernel\.ko_shared)"#,
            with: "$1\n        $2",
            options: .regularExpression
        )
        // `#endif` may be glued to the next routed call: `#endifKoKernel…`
        result = result.replacingOccurrences(
            of: #"#endif(KoKernel\.ko_shared)"#,
            with: "#endif\n        $1",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"#endif(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "#endif\n        $1",
            options: .regularExpression
        )
        // Legacy: `#endif\nKoKernel…` corrupted to `#KoKernel…`
        result = result.replacingOccurrences(
            of: #"#KoKernel\.ko_shared"#,
            with: "#endif\n        KoKernel.ko_shared",
            options: .regularExpression
        )
        result = result.replacingOccurrences(
            of: #"#(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "#endif\n        $1",
            options: .regularExpression
        )
        // Split glued KoKernel holder refs from routed calls: `ko_c65_900KoR950_0.` → two lines
        result = result.replacingOccurrences(
            of: #"(\bko_[a-f0-9_]+)(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n        $2",
            options: .regularExpression
        )
        // Split glued expression tail from KoKernel call: `+ key3KoKernel.ko_shared` → two lines
        result = result.replacingOccurrences(
            of: #"(\+ [A-Za-z_][A-Za-z0-9_]*)(KoKernel\.ko_shared)"#,
            with: "$1\n            $2",
            options: .regularExpression
        )
        // Split assignment RHS glued to KoKernel call: `orderKoKernel.ko_shared` → two lines
        result = result.replacingOccurrences(
            of: #"(= [A-Za-z_][A-Za-z0-9_]*)(KoKernel\.ko_shared)"#,
            with: "$1\n        $2",
            options: .regularExpression
        )
        // Split glued locals/keywords from routed calls: `mapKoR948_0.` / `logUUidKoRC3B_13.` → two lines
        result = result.replacingOccurrences(
            of: #"(\b[A-Za-z_][A-Za-z0-9_]{0,63})(KoR([A-F0-9]+)_([0-9]+(?:_[0-9]+)?)\.)"#,
            with: "$1\n        $2",
            options: .regularExpression
        )
        result = KoSwiftSourceFormatter.repairPostfixForceUnwrapSpacing(result)
        return result
    }
}

enum KoRegroupObjcSelectorRewriter {
    static func rewrite(_ text: String, plan: KoRegroupPlan) -> String {
        guard !plan.objcMethodRouting.isEmpty else { return text }
        var result = text
        let sorted = plan.objcMethodRouting.keys.sorted { $0.count > $1.count }
        for name in sorted {
            guard let route = plan.objcMethodRouting[name] else { continue }
            let selector = "#selector(\(route.selectorType).\(name)"
            let kernelSelector = "#selector(KoKernel.\(name)"

            result = result.replacingOccurrences(
                of: "addTarget(KoKernel.ko_shared, action: \(kernelSelector)",
                with: "addTarget(\(route.targetAccessPath), action: \(selector)"
            )
            result = result.replacingOccurrences(
                of: "addObserver(KoKernel.ko_shared, selector: \(kernelSelector)",
                with: "addObserver(\(route.targetAccessPath), selector: \(selector)"
            )
            result = result.replacingOccurrences(
                of: "target: KoKernel.ko_shared, action: \(kernelSelector)",
                with: "target: \(route.targetAccessPath), action: \(selector)"
            )
            result = result.replacingOccurrences(of: kernelSelector, with: selector)
            result = result.replacingOccurrences(
                of: "#selector(\(name)",
                with: selector
            )

            let selfTargetPatterns: [(String, String)] = [
                (
                    "addTarget(self, action: \(selector)",
                    "addTarget(\(route.targetAccessPath), action: \(selector)"
                ),
                (
                    "addObserver(self, selector: \(selector)",
                    "addObserver(\(route.targetAccessPath), selector: \(selector)"
                ),
                (
                    "target: self, action: \(selector)",
                    "target: \(route.targetAccessPath), action: \(selector)"
                ),
            ]
            for (from, to) in selfTargetPatterns {
                result = result.replacingOccurrences(of: from, with: to)
            }
            // let selector = #selector(Route.method); addObserver(self, selector: selector, ...)
            if result.contains("= \(selector)") {
                result = result.replacingOccurrences(
                    of: "addObserver(self, selector: selector,",
                    with: "addObserver(\(route.targetAccessPath), selector: selector,"
                )
                result = result.replacingOccurrences(
                    of: "addTarget(self, action: action,",
                    with: "addTarget(\(route.targetAccessPath), action: action,"
                )
            }
            if name == "ko_objc_webOnNotification" {
                result = KoRegroupNotificationObserverRepair.repair(result, regroupPlan: plan)
            }
        }
        return result
    }
}

enum KoRegroupFileMerger {
    static func mergeImports(into source: String, imports: [String]) -> String {
        let needed = Set(imports).subtracting(existingImports(in: source))
        guard !needed.isEmpty else { return source }
        var lines = source.components(separatedBy: "\n")
        var insertIndex = 0
        while insertIndex < lines.count {
            let t = lines[insertIndex].trimmingCharacters(in: .whitespaces)
            if t.hasPrefix("import ") || t.hasPrefix("@preconcurrency import ") {
                insertIndex += 1
                continue
            }
            if t.isEmpty && insertIndex > 0 && lines[insertIndex - 1].hasPrefix("import") {
                insertIndex += 1
                continue
            }
            break
        }
        lines.insert(contentsOf: needed.sorted(), at: insertIndex)
        return lines.joined(separator: "\n")
    }

    private static func existingImports(in source: String) -> Set<String> {
        Set(
            source.components(separatedBy: "\n").compactMap { line -> String? in
                let t = line.trimmingCharacters(in: .whitespaces)
                if t.hasPrefix("import ") || t.hasPrefix("@preconcurrency import ") { return t }
                return nil
            }
        )
    }

    /// Layer-2 类型块应追加在 host 类型闭合 `}` 之后，避免嵌套进 host 导致缺 `}`。
    static func appendLayer2Blocks(to source: String, hostClassName: String, blocks: [String]) -> String {
        guard !blocks.isEmpty else { return source }
        let payload = blocks.joined()
        if let close = primaryTypeCloseBrace(in: source, typeName: hostClassName) {
            let insertAt = source.index(after: close)
            if insertAt >= source.endIndex {
                return source + payload
            }
            return String(source[..<insertAt]) + payload + String(source[insertAt...])
        }
        return source + "\n}\n" + payload
    }

    private static func primaryTypeCloseBrace(in source: String, typeName: String) -> String.Index? {
        for marker in ["final class \(typeName)", "class \(typeName)", "struct \(typeName)", "enum \(typeName)"] {
            guard let start = source.range(of: marker),
                  let open = source[start.upperBound...].firstIndex(of: "{")
            else { continue }
            return findMatchingCloseBrace(in: source, open: open)
        }
        return nil
    }

    private static func findMatchingCloseBrace(in source: String, open: String.Index) -> String.Index? {
        var depth = 0
        var index = open
        while index < source.endIndex {
            let ch = source[index]
            if ch == "{" { depth += 1 }
            if ch == "}" {
                depth -= 1
                if depth == 0 { return index }
            }
            index = source.index(after: index)
        }
        return nil
    }
}

enum KoRegroupOrphanCleaner {
    /// Removes layer-2 orphan files (e.g. KoRA86_3_1.swift) only after their types were merged into a host file.
    static func cleanLayer2Orphans(directory: URL, projectPath: URL) throws -> [String] {
        let pattern = try NSRegularExpression(pattern: #"^KoR[A-F0-9]+(?:_\d+){2,}\.swift$"#)
        let urls = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "swift" }

        var deleted: [String] = []
        for url in urls {
            let name = url.lastPathComponent
            let range = NSRange(name.startIndex..., in: name)
            guard pattern.firstMatch(in: name, range: range) != nil else { continue }
            let text = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            let localNames = typeNames(in: text)
            guard !localNames.isEmpty else { continue }
            let elsewhere = KoRegroupFilePlacement.declaredTypeNames(
                in: directory,
                excluding: [name]
            )
            guard localNames.allSatisfy({ elsewhere.contains($0) }) else { continue }
            try FileManager.default.removeItem(at: url)
            deleted.append(name)
        }
        if !deleted.isEmpty {
            try KoRegroupPBXWriter.removeFiles(deleted, projectPath: projectPath)
        }
        return deleted
    }

    private static func typeNames(in source: String) -> Set<String> {
        var names = Set(KoRegroupTypeBlockExtractor.orderedTypeNames(in: source))
        guard let regex = try? NSRegularExpression(
            pattern: #"(?:final\s+class|class|struct|enum)\s+([A-Za-z_][A-Za-z0-9_]*)"#
        ) else { return names }
        let range = NSRange(source.startIndex..., in: source)
        for match in regex.matches(in: source, options: [], range: range) where match.numberOfRanges > 1 {
            guard let swiftRange = Range(match.range(at: 1), in: source) else { continue }
            names.insert(String(source[swiftRange]))
        }
        return names
    }
}

enum KoRegroupPBXWriter {
    private static let runnerSourcesMarker = "KoKernel.swift in Sources"
    private static let testSourcesMarker = "KoPostTests.swift in Sources"

    static func addFiles(_ fileNames: [String], projectPath: URL, seed: UInt64) throws {
        guard !fileNames.isEmpty else { return }
        var text = try String(contentsOf: projectPath, encoding: .utf8)
        var rng = KoSeededRNG(seed: seed ^ 0x0B0A0DE5)
        var usedIDs = existingObjectIDs(in: text)
        let ordered = rng.shuffled(fileNames)
        for fileName in ordered {
            if text.contains("/* \(fileName) in Sources */") {
                continue
            }
            if let fileID = fileReferenceID(for: fileName, in: text) {
                try insertRunnerSourcesEntry(
                    fileName: fileName,
                    fileID: fileID,
                    text: &text,
                    usedIDs: &usedIDs,
                    rng: &rng
                )
                if !coreGroupContains(fileID: fileID, in: text),
                   let point = coreGroupInsertPoint(in: text, rng: &rng)
                {
                    text.insert(contentsOf: "\n\t\t\t\t\(fileID) /* \(fileName) */,", at: point)
                }
                continue
            }
            let buildID = uniqueUUID(rng: &rng, usedIDs: &usedIDs)
            let fileID = uniqueUUID(rng: &rng, usedIDs: &usedIDs)
            let buildLine = "\t\t\(buildID) /* \(fileName) in Sources */ = {isa = PBXBuildFile; fileRef = \(fileID) /* \(fileName) */; };"
            let fileLine = "\t\t\(fileID) /* \(fileName) */ = {isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = \(fileName); sourceTree = \"<group>\"; };"

            if let range = text.range(of: "/* End PBXBuildFile section */") {
                text.insert(contentsOf: buildLine + "\n", at: range.lowerBound)
            }
            if let range = text.range(of: "/* End PBXFileReference section */") {
                text.insert(contentsOf: fileLine + "\n", at: range.lowerBound)
            }
            if let point = coreGroupInsertPoint(in: text, rng: &rng) {
                text.insert(contentsOf: "\n\t\t\t\t\(fileID) /* \(fileName) */,", at: point)
            }
            if let point = runnerSourcesInsertPoint(in: text, rng: &rng) {
                text.insert(contentsOf: "\n\t\t\t\t\(buildID) /* \(fileName) in Sources */,", at: point)
            }
        }
        try text.write(to: projectPath, atomically: true, encoding: .utf8)
    }

    /// Core 目录内 Ko*.swift 必须编进 Runner（含 KoKernel），不能仅挂在 RunnerTests Sources。
    static func syncCoreSwiftFilesToRunnerTarget(in directory: URL, projectPath: URL, seed: UInt64) throws -> [String] {
        guard FileManager.default.fileExists(atPath: projectPath.path) else { return [] }
        let urls = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        let fileNames = urls
            .filter { $0.pathExtension == "swift" }
            .map(\.lastPathComponent)
            .filter { $0.hasPrefix("Ko") }
            .sorted()
        guard !fileNames.isEmpty else { return [] }
        var text = try String(contentsOf: projectPath, encoding: .utf8)
        var rng = KoSeededRNG(seed: seed ^ 0x0B0A0C0E)
        var usedIDs = existingObjectIDs(in: text)
        var repaired: [String] = []
        for fileName in fileNames {
            let changed = try repairCoreFileTargetMembership(
                fileName: fileName,
                text: &text,
                usedIDs: &usedIDs,
                rng: &rng
            )
            if changed { repaired.append(fileName) }
        }
        if !repaired.isEmpty {
            try text.write(to: projectPath, atomically: true, encoding: .utf8)
        }
        return repaired
    }

    private static func repairCoreFileTargetMembership(
        fileName: String,
        text: inout String,
        usedIDs: inout Set<String>,
        rng: inout KoSeededRNG
    ) throws -> Bool {
        var changed = false
        if let fileID = fileReferenceID(for: fileName, in: text) {
            changed = removeSourcesEntries(buildMarker: fileName, fromTestPhase: &text) || changed
            if !runnerSourcesContains(buildMarker: fileName, in: text) {
                try insertRunnerSourcesEntry(
                    fileName: fileName,
                    fileID: fileID,
                    text: &text,
                    usedIDs: &usedIDs,
                    rng: &rng
                )
                changed = true
            }
            if !coreGroupContains(fileID: fileID, in: text) {
                if let point = coreGroupInsertPoint(in: text, rng: &rng) {
                    text.insert(contentsOf: "\n\t\t\t\t\(fileID) /* \(fileName) */,", at: point)
                    changed = true
                }
            }
            return changed
        }
        return false
    }

    private static func insertRunnerSourcesEntry(
        fileName: String,
        fileID: String,
        text: inout String,
        usedIDs: inout Set<String>,
        rng: inout KoSeededRNG
    ) throws {
        guard !runnerSourcesContains(buildMarker: fileName, in: text) else { return }
        let buildID = uniqueUUID(rng: &rng, usedIDs: &usedIDs)
        let buildLine = "\t\t\(buildID) /* \(fileName) in Sources */ = {isa = PBXBuildFile; fileRef = \(fileID) /* \(fileName) */; };"
        if let range = text.range(of: "/* End PBXBuildFile section */") {
            text.insert(contentsOf: buildLine + "\n", at: range.lowerBound)
        }
        if let point = runnerSourcesInsertPoint(in: text, rng: &rng) {
            text.insert(contentsOf: "\n\t\t\t\t\(buildID) /* \(fileName) in Sources */,", at: point)
        }
    }

    private static func runnerSourcesContains(buildMarker fileName: String, in text: String) -> Bool {
        guard let filesRange = sourcesPhaseFilesRange(in: text, containing: runnerSourcesMarker) else { return false }
        return text[filesRange].contains("/* \(fileName) in Sources */")
    }

    private static func coreGroupContains(fileID: String, in text: String) -> Bool {
        guard let childrenRange = coreGroupChildrenRange(in: text) else { return false }
        return text[childrenRange].contains(fileID)
    }

    @discardableResult
    private static func removeSourcesEntries(buildMarker fileName: String, fromTestPhase text: inout String) -> Bool {
        guard let filesRange = sourcesPhaseFilesRange(in: text, containing: testSourcesMarker) else { return false }
        let body = String(text[filesRange])
        let marker = "/* \(fileName) in Sources */"
        guard body.contains(marker) else { return false }
        let lines = body
            .split(separator: "\n", omittingEmptySubsequences: false)
            .filter { !$0.contains(marker) }
        let cleaned = lines.joined(separator: "\n")
        text.replaceSubrange(filesRange, with: cleaned)
        return true
    }

    private static func fileReferenceID(for fileName: String, in text: String) -> String? {
        guard let regex = try? NSRegularExpression(
            pattern: #"(\w+) /\* \#(NSRegularExpression.escapedPattern(for: fileName)) \*/ = \{isa = PBXFileReference;"#
        ) else { return nil }
        let range = NSRange(text.startIndex..., in: text)
        guard let match = regex.firstMatch(in: text, options: [], range: range),
              match.numberOfRanges > 1,
              let idRange = Range(match.range(at: 1), in: text)
        else { return nil }
        return String(text[idRange])
    }

    private static func sourcesPhaseFilesRange(in text: String, containing marker: String) -> Range<String.Index>? {
        guard let regex = try? NSRegularExpression(
            pattern: #"isa = PBXSourcesBuildPhase;\s*buildActionMask = \d+;\s*files = \(([\s\S]*?)\);\s*runOnlyForDeploymentPostprocessing = 0;"#
        ) else { return nil }
        let fullRange = NSRange(text.startIndex..., in: text)
        for match in regex.matches(in: text, options: [], range: fullRange) {
            guard match.numberOfRanges > 1,
                  let filesRange = Range(match.range(at: 1), in: text)
            else { continue }
            if text[filesRange].contains(marker) {
                return filesRange
            }
        }
        return nil
    }

    private static func coreGroupChildrenRange(in text: String) -> Range<String.Index>? {
        guard let regex = try? NSRegularExpression(
            pattern: #"\/\* Core \*\/ = \{\s*isa = PBXGroup;\s*children = \(([\s\S]*?)\);\s*(?:name = Core;\s*)?path = Core;"#
        ) else { return nil }
        guard let match = regex.firstMatch(in: text, options: [], range: NSRange(text.startIndex..., in: text)),
              match.numberOfRanges > 1,
              let range = Range(match.range(at: 1), in: text)
        else { return nil }
        return range
    }

    private static func coreGroupInsertPoint(in text: String, rng: inout KoSeededRNG) -> String.Index? {
        guard let childrenRange = coreGroupChildrenRange(in: text) else { return nil }
        let body = String(text[childrenRange])
        guard let regex = try? NSRegularExpression(pattern: #"\/\* Ko[^*]+\.swift \*\/,"#) else {
            return childrenRange.upperBound
        }
        let matches = regex.matches(in: body, options: [], range: NSRange(body.startIndex..., in: body))
        guard !matches.isEmpty else { return childrenRange.upperBound }
        let pick = matches[rng.nextInt(upperBound: matches.count)]
        guard let relative = Range(pick.range, in: body) else { return childrenRange.upperBound }
        let offset = body.distance(from: body.startIndex, to: relative.upperBound)
        return text.index(childrenRange.lowerBound, offsetBy: offset)
    }

    private static func runnerSourcesInsertPoint(in text: String, rng: inout KoSeededRNG) -> String.Index? {
        guard let filesRange = sourcesPhaseFilesRange(in: text, containing: runnerSourcesMarker) else { return nil }
        let body = String(text[filesRange])
        guard let regex = try? NSRegularExpression(pattern: #"\/\* Ko[^*]+\.swift in Sources \*\/,"#) else {
            return filesRange.upperBound
        }
        let matches = regex.matches(in: body, options: [], range: NSRange(body.startIndex..., in: body))
        guard !matches.isEmpty else { return filesRange.upperBound }
        let pick = matches[rng.nextInt(upperBound: matches.count)]
        guard let relative = Range(pick.range, in: body) else { return filesRange.upperBound }
        return text.index(filesRange.lowerBound, offsetBy: body.distance(from: body.startIndex, to: relative.upperBound))
    }

    static func removeFiles(_ fileNames: [String], projectPath: URL) throws {
        guard !fileNames.isEmpty else { return }
        var text = try String(contentsOf: projectPath, encoding: .utf8)
        let lines = text.split(separator: "\n", omittingEmptySubsequences: false).filter { line in
            !fileNames.contains(where: { line.contains($0) })
        }
        text = lines.joined(separator: "\n")
        try text.write(to: projectPath, atomically: true, encoding: .utf8)
    }

    /// 删除 pbx 中引用但磁盘不存在的 KoR*.swift（中断/重跑遗留）。
    static func pruneMissingKoRFiles(in directory: URL, projectPath: URL) throws -> [String] {
        guard FileManager.default.fileExists(atPath: projectPath.path) else { return [] }
        var text = try String(contentsOf: projectPath, encoding: .utf8)
        guard let regex = try? NSRegularExpression(pattern: #"\/\* (KoR[^*]+\.swift) \*\/"#) else {
            return []
        }
        let ns = text as NSString
        let matches = regex.matches(in: text, range: NSRange(location: 0, length: ns.length))
        var missing = Set<String>()
        for match in matches where match.numberOfRanges >= 2 {
            let name = ns.substring(with: match.range(at: 1))
            guard name.hasSuffix(".swift"), name.hasPrefix("KoR") else { continue }
            let url = directory.appendingPathComponent(name)
            if !FileManager.default.fileExists(atPath: url.path) {
                missing.insert(name)
            }
        }
        guard !missing.isEmpty else { return [] }
        try removeFiles(Array(missing).sorted(), projectPath: projectPath)
        return Array(missing).sorted()
    }

    private static func existingObjectIDs(in text: String) -> Set<String> {
        guard let regex = try? NSRegularExpression(pattern: #"\t\t(\w+) /\* "#) else { return [] }
        var ids = Set<String>()
        let range = NSRange(text.startIndex..., in: text)
        for match in regex.matches(in: text, options: [], range: range) where match.numberOfRanges > 1 {
            guard let idRange = Range(match.range(at: 1), in: text) else { continue }
            ids.insert(String(text[idRange]))
        }
        return ids
    }

    private static func uniqueUUID(rng: inout KoSeededRNG, usedIDs: inout Set<String>) -> String {
        for _ in 0..<10_000 {
            let candidate = uuid(rng: &rng)
            if usedIDs.insert(candidate).inserted {
                return candidate
            }
        }
        fatalError("KoRegroupPBXWriter: exhausted unique PBX object IDs")
    }

    private static func uuid(rng: inout KoSeededRNG) -> String {
        String(format: "18F1A%06X2F70000100000000", rng.nextInt(upperBound: 0xFFFFFF) + 0x100000)
    }
}
