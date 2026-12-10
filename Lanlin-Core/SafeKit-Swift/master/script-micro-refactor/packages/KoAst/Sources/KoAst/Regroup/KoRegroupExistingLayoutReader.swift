import Foundation
import SwiftParser
import SwiftSyntax

struct KoRegroupExistingLayout {
    let classes: [KoRegroupClassPlan]
    let delegateClasses: [KoRegroupDelegateClassPlan]
    let anchorMethods: Set<String>
    let objcRouting: [String: KoRegroupObjcRoute]
}

enum KoRegroupExistingLayoutReader {
    /// func-wrapper 规划：只要 class layout，跳过 delegate/objc/anchor 扫描。
    static func readWrapClasses(directory: URL, kernelSource: String) -> [KoRegroupClassPlan] {
        read(directory: directory, kernelSource: kernelSource, includeAuxiliaryRouting: false).classes
    }

    static func read(
        directory: URL,
        kernelSource: String,
        includeAuxiliaryRouting: Bool = true
    ) -> KoRegroupExistingLayout {
        let kernelMaps = parseKernelMaps(from: kernelSource)
        var classes: [KoRegroupClassPlan] = []
        var classIndex = 0

        let urls = (try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter { $0.pathExtension == "swift" && $0.lastPathComponent.hasPrefix("KoR") }) ?? []

        var hostContexts: [String: KoRegroupHostContext] = [:]
        for url in urls.sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) {
            let source = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            let fileName = url.lastPathComponent
            guard let primary = KoRegroupTypeKind.primaryKoRType(in: source) else { continue }
            if let context = KoRegroupHostContextReader.read(
                from: source,
                fileName: fileName,
                kernelHolderMap: kernelMaps.classToHolder,
                kernelInitParamMap: kernelMaps.initParams
            ) {
                hostContexts[primary.name] = context.enriched(kernelInitParamMap: kernelMaps.initParams)
            }
        }

        for url in urls.sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) {
            let source = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            let fileName = url.lastPathComponent
            let imports = parseImports(from: source)
            let typeNames = KoRegroupTypeBlockExtractor.orderedTypeNames(in: source)
            guard !typeNames.isEmpty else { continue }

            let primaryName = typeNames[0]
            let primaryBlock = KoRegroupTypeBlockExtractor.block(source: source, typeName: primaryName) ?? ""
            let holderProps = parseHolderProperties(in: primaryBlock)

            let tree = KoSyntaxParser.parse(
                file: KoSourceFile(url: url, relativePath: fileName, text: source)
            )
            let allMethods = KoRegroupMethodExtractor(file: fileName).extract(tree: tree)

            for typeName in typeNames {
                guard let block = KoRegroupTypeBlockExtractor.block(source: source, typeName: typeName) else { continue }
                let typeKind = inferTypeKind(block: block, typeName: typeName)
                let metadata = inferClassMetadata(
                    typeName: typeName,
                    block: block,
                    fileName: fileName,
                    primaryName: primaryName,
                    holderProps: holderProps,
                    kernelMaps: kernelMaps,
                    hostContexts: hostContexts
                )
                let typeMethods = allMethods.filter { $0.extendedType == typeName && !$0.isProtocolRequirement }
                let implNames = Set(typeMethods.filter { $0.name.hasSuffix("Impl") }.map(\.name))
                let childTypes = Set(holderProps.map(\.className))
                let childMethodNames = Set(
                    allMethods
                        .filter { childTypes.contains($0.extendedType ?? "") }
                        .map(\.name)
                )
                let eligible = typeMethods.filter { method in
                    guard shouldIncludeMethod(method) else { return false }
                    if method.name.hasSuffix("Impl") { return false }
                    if KoStorageCallLiteralPolicy.isStorageSyncMethod(method.name) { return false }
                    if let companion = KoRegroupMethodPairing.implCompanionName(for: method.name),
                       implNames.contains(companion)
                    {
                        return false
                    }
                    if typeName == primaryName, !holderProps.isEmpty, childMethodNames.contains(method.name) {
                        return false
                    }
                    if isPureFacadeForwarder(method, holderNames: metadata.holderNames) { return false }
                    return true
                }
                guard !eligible.isEmpty || metadata.isStructuralHost else { continue }

                let methodPlans = eligible.map { method in
                    KoRegroupMethodPlan(
                        method: method,
                        classIndex: classIndex,
                        wrapStyle: .direct,
                        syntheticParams: [],
                        comment: nil
                    )
                }

                let holderProtocolName = inferHolderProtocolName(
                    className: typeName,
                    protocols: metadata.protocols,
                    kernelMaps: kernelMaps,
                    source: source
                )
                classes.append(
                    KoRegroupClassPlan(
                        index: classIndex,
                        className: typeName,
                        fileName: fileName,
                        typeKind: typeKind,
                        form: metadata.form,
                        koSingletonName: metadata.singletonName ?? "ko_shared",
                        koKernelPropertyName: metadata.kernelPropertyName,
                        initParamName: metadata.initParamName,
                        koKernelHolderName: metadata.kernelHolderName,
                        hostContainer: metadata.hostContainer,
                        visibility: metadata.visibility,
                        superclass: metadata.superclass,
                        protocols: metadata.protocols,
                        holderProtocolName: holderProtocolName,
                        methods: methodPlans,
                        imports: imports
                    )
                )
                classIndex += 1
            }
        }

        let delegateClasses: [KoRegroupDelegateClassPlan]
        let anchorMethods: Set<String>
        let objcRouting: [String: KoRegroupObjcRoute]
        if includeAuxiliaryRouting {
            delegateClasses = readDelegateClasses(directory: directory, kernelSource: kernelSource)
            anchorMethods = parseKernelAnchorMethods(from: kernelSource)
            objcRouting = KoRegroupPlanner.buildObjcRouting(from: classes)
        } else {
            delegateClasses = []
            anchorMethods = []
            objcRouting = [:]
        }

        return KoRegroupExistingLayout(
            classes: classes,
            delegateClasses: delegateClasses,
            anchorMethods: anchorMethods,
            objcRouting: objcRouting
        )
    }

    private struct KernelMaps {
        let classToHolder: [String: String]
        let holderToClass: [String: String]
        let initParams: [String: String]
        /// KoKernel 上以 `KoRXXXProtocol` 声明的 L1 holder 对应具体类名。
        let protocolTypedClasses: Set<String>
    }

    private struct ClassMetadata {
        let form: KoRegroupClassForm
        let singletonName: String?
        let kernelPropertyName: String
        let initParamName: String
        let kernelHolderName: String?
        let hostContainer: KoRegroupHostContext?
        let visibility: KoRegroupClassVisibility?
        let superclass: String?
        let protocols: [String]
        let holderNames: [String]
        let isStructuralHost: Bool
    }

    private static func inferHolderProtocolName(
        className: String,
        protocols: [String],
        kernelMaps: KernelMaps,
        source: String
    ) -> String? {
        let proto = KoRegroupProtocolHolder.protocolName(for: className)
        guard kernelMaps.protocolTypedClasses.contains(className)
            || protocols.contains(proto)
            || source.contains("protocol \(proto)")
        else { return nil }
        return proto
    }

    private static func parseKernelMaps(from source: String) -> KernelMaps {
        var classToHolder: [String: String] = [:]
        var holderToClass: [String: String] = [:]
        var initParams: [String: String] = [:]
        var protocolTypedClasses: Set<String> = []

        if let regex = try? NSRegularExpression(pattern: #"var (ko_\w+): (KoR\w+)\s*(?:!|\?|=|\{)"#) {
            let ns = source as NSString
            for match in regex.matches(in: source, range: NSRange(location: 0, length: ns.length)) {
                guard match.numberOfRanges > 2,
                      let holderRange = Range(match.range(at: 1), in: source),
                      let classRange = Range(match.range(at: 2), in: source)
                else { continue }
                let holder = String(source[holderRange])
                let typeName = String(source[classRange])
                registerClassHolder(
                    classToHolder: &classToHolder,
                    holderToClass: &holderToClass,
                    holder: holder,
                    typeName: typeName,
                    protocolTypedClasses: &protocolTypedClasses
                )
            }
        }

        if let regex = try? NSRegularExpression(pattern: #"(ko_\w+) = (KoR\w+)\((\w+): self\)"#) {
            let ns = source as NSString
            for match in regex.matches(in: source, range: NSRange(location: 0, length: ns.length)) {
                guard match.numberOfRanges > 3,
                      let holderRange = Range(match.range(at: 1), in: source),
                      let classRange = Range(match.range(at: 2), in: source),
                      let paramRange = Range(match.range(at: 3), in: source)
                else { continue }
                let holder = String(source[holderRange])
                let className = String(source[classRange])
                initParams[className] = String(source[paramRange])
                registerClassHolder(
                    classToHolder: &classToHolder,
                    holderToClass: &holderToClass,
                    holder: holder,
                    typeName: className,
                    protocolTypedClasses: &protocolTypedClasses
                )
            }
        }

        return KernelMaps(
            classToHolder: classToHolder,
            holderToClass: holderToClass,
            initParams: initParams,
            protocolTypedClasses: protocolTypedClasses
        )
    }

    /// `KoRCE6_7Protocol` holder 属性也要映射到具体类 `KoRCE6_7`（func-wrapper 读 layout 时用）。
    private static func registerClassHolder(
        classToHolder: inout [String: String],
        holderToClass: inout [String: String],
        holder: String,
        typeName: String,
        protocolTypedClasses: inout Set<String>
    ) {
        classToHolder[typeName] = holder
        holderToClass[holder] = typeName
        if typeName.hasSuffix("Protocol"), typeName.count > "Protocol".count {
            let concrete = String(typeName.dropLast("Protocol".count))
            if concrete.hasPrefix("KoR") {
                classToHolder[concrete] = holder
                protocolTypedClasses.insert(concrete)
            }
        }
    }

    private static func parseImports(from source: String) -> Set<String> {
        Set(
            source.components(separatedBy: "\n").filter { line in
                let trimmed = line.trimmingCharacters(in: .whitespaces)
                return trimmed.hasPrefix("import ") || trimmed.hasPrefix("@preconcurrency import ")
            }
        )
    }

    private static func parseHolderProperties(in block: String) -> [(holder: String, className: String)] {
        guard let regex = try? NSRegularExpression(
            pattern: #"(?:lazy )?var (ko_\w+): (KoR\w+)\s*(?:!|\?|=|\{)"#
        ) else { return [] }
        let ns = block as NSString
        var result: [(String, String)] = []
        for match in regex.matches(in: block, range: NSRange(location: 0, length: ns.length)) {
            guard match.numberOfRanges > 2,
                  let holderRange = Range(match.range(at: 1), in: block),
                  let classRange = Range(match.range(at: 2), in: block)
            else { continue }
            result.append((String(block[holderRange]), String(block[classRange])))
        }
        return result
    }

    private static func inferTypeKind(block: String, typeName: String) -> KoRegroupTypeKind {
        if block.hasPrefix("final class \(typeName)") || block.hasPrefix("class \(typeName)") { return .class }
        if block.hasPrefix("struct \(typeName)") { return .struct }
        return .enum
    }

    private static func inferClassMetadata(
        typeName: String,
        block: String,
        fileName: String,
        primaryName: String,
        holderProps: [(holder: String, className: String)],
        kernelMaps: KernelMaps,
        hostContexts: [String: KoRegroupHostContext]
    ) -> ClassMetadata {
        let holderNames = holderProps.map(\.holder)
        let isPrimary = typeName == primaryName
        let inherited = parseInheritedTypes(from: block, typeName: typeName)

        if let singleton = KoRegroupTypeBlockExtractor.capture(
            #"static let (ko_\w+) = \#(NSRegularExpression.escapedPattern(for: typeName))\(\)"#,
            in: block
        ) {
            let kernelProp = KoRegroupTypeBlockExtractor.capture(#"var (ko_\w+): KoKernel"#, in: block) ?? "ko_host"
            return ClassMetadata(
                form: .singleton,
                singletonName: singleton,
                kernelPropertyName: kernelProp,
                initParamName: "value",
                kernelHolderName: kernelMaps.classToHolder[typeName],
                hostContainer: nil,
                visibility: nil,
                superclass: inherited.superclass,
                protocols: inherited.protocols,
                holderNames: holderNames,
                isStructuralHost: !holderProps.isEmpty
            )
        }

        if block.contains("init("), block.contains(": KoKernel") {
            let kernelProp = KoRegroupTypeBlockExtractor.capture(#"var (ko_\w+): KoKernel"#, in: block) ?? "ko_base"
            let initParam = KoRegroupTypeBlockExtractor.capture(#"init\((\w+): KoKernel\)"#, in: block)
                ?? kernelMaps.initParams[typeName]
                ?? "value"

            if !isPrimary, let host = hostContexts[primaryName],
               let holderEntry = holderProps.first(where: { $0.className == typeName })
            {
                return ClassMetadata(
                    form: .instance,
                    singletonName: nil,
                    kernelPropertyName: kernelProp,
                    initParamName: initParam,
                    kernelHolderName: holderEntry.holder,
                    hostContainer: host,
                    visibility: .internal,
                    superclass: inherited.superclass,
                    protocols: inherited.protocols,
                    holderNames: [],
                    isStructuralHost: false
                )
            }

            return ClassMetadata(
                form: .instance,
                singletonName: nil,
                kernelPropertyName: kernelProp,
                initParamName: initParam,
                kernelHolderName: kernelMaps.classToHolder[typeName],
                hostContainer: nil,
                visibility: nil,
                superclass: inherited.superclass,
                protocols: inherited.protocols,
                holderNames: holderNames,
                isStructuralHost: !holderProps.isEmpty
            )
        }

        if block.contains("static func") {
            return ClassMetadata(
                form: .staticMethods,
                singletonName: nil,
                kernelPropertyName: typeName,
                initParamName: "value",
                kernelHolderName: nil,
                hostContainer: nil,
                visibility: nil,
                superclass: inherited.superclass,
                protocols: inherited.protocols,
                holderNames: holderNames,
                isStructuralHost: !holderProps.isEmpty
            )
        }

        return ClassMetadata(
            form: .instance,
            singletonName: nil,
            kernelPropertyName: "ko_host",
            initParamName: "value",
            kernelHolderName: kernelMaps.classToHolder[typeName],
            hostContainer: nil,
            visibility: nil,
            superclass: inherited.superclass,
            protocols: inherited.protocols,
            holderNames: holderNames,
            isStructuralHost: !holderProps.isEmpty
        )
    }

    private static func parseInheritedTypes(from block: String, typeName: String) -> (superclass: String?, protocols: [String]) {
        guard let regex = try? NSRegularExpression(
            pattern: #"(?:final class|struct|enum)\s+\#(NSRegularExpression.escapedPattern(for: typeName))\s*:\s*([^{]+)"#
        ) else { return (nil, []) }
        let ns = block as NSString
        guard let match = regex.firstMatch(in: block, range: NSRange(location: 0, length: ns.length)),
              match.numberOfRanges > 1,
              let range = Range(match.range(at: 1), in: block)
        else { return (nil, []) }
        let items = String(block[range])
            .split(separator: ",")
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty }
        return KoRegroupSystemSuperclass.parseLeadingSuperclass(from: items)
    }

    private static func shouldIncludeMethod(_ method: KoRegroupExtractedMethod) -> Bool {
        guard method.name.hasPrefix("ko_") else { return false }
        if method.name.hasPrefix("ko_objc_") { return true }
        if method.hasObjcAttribute { return true }
        if method.isOverride { return false }
        return true
    }

    private static func isPureFacadeForwarder(_ method: KoRegroupExtractedMethod, holderNames: [String]) -> Bool {
        guard !method.name.hasPrefix("ko_objc_") else { return true }
        let body = method.bodyText
        if body.contains("ko-split:") { return false }
        let lines = body
            .components(separatedBy: .newlines)
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty && !$0.hasPrefix("//") }
        guard lines.count <= 2 else { return false }
        let joined = lines.joined(separator: " ")
        for holder in holderNames {
            if joined.contains("\(holder).\(method.name)") { return true }
        }
        if lines.count == 1, joined.contains(".\(method.name)(") {
            if joined.contains("KoKernel.ko_shared.") || joined.contains(".ko_") {
                return !joined.contains("ko-split:")
            }
        }
        return false
    }

    private static func parseKernelAnchorMethods(from kernelSource: String) -> Set<String> {
        var names = Set<String>()
        if let regex = try? NSRegularExpression(pattern: #"func (ko_[A-Za-z0-9_]+)\("#) {
            let ns = kernelSource as NSString
            for match in regex.matches(in: kernelSource, range: NSRange(location: 0, length: ns.length)) {
                guard match.numberOfRanges > 1,
                      let range = Range(match.range(at: 1), in: kernelSource)
                else { continue }
                names.insert(String(kernelSource[range]))
            }
        }
        return names
    }

    private static func readDelegateClasses(directory: URL, kernelSource: String) -> [KoRegroupDelegateClassPlan] {
        let kernelMaps = parseKernelMaps(from: kernelSource)
        var result: [KoRegroupDelegateClassPlan] = []

        for (className, holderName) in kernelMaps.classToHolder.sorted(by: { $0.key < $1.key }) {
            guard let url = findFile(containing: className, in: directory) else { continue }
            let source = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            guard let block = KoRegroupTypeBlockExtractor.block(source: source, typeName: className),
                  block.contains("NSObject"),
                  block.contains("Delegate") || block.contains("Observer") || block.contains("WKScriptMessageHandler")
            else { continue }

            let protocols = parseInheritedTypes(from: block, typeName: className).protocols
            guard !protocols.isEmpty else { continue }

            let kernelProp = KoRegroupTypeBlockExtractor.capture(#"var (ko_\w+): KoKernel"#, in: block) ?? "ko_host"
            let initParam = KoRegroupTypeBlockExtractor.capture(#"init\((\w+): KoKernel\)"#, in: block)
                ?? kernelMaps.initParams[className]
                ?? "value"

            let tree = KoSyntaxParser.parse(
                file: KoSourceFile(url: url, relativePath: url.lastPathComponent, text: source)
            )
            let methods = KoRegroupMethodExtractor(file: url.lastPathComponent).extract(tree: tree)
            let delegateMethods = methods.filter { $0.extendedType == className && !$0.name.hasPrefix("ko_") && !$0.isProtocolRequirement }

            var systemMethods: [KoRegroupDelegateMethodPlan] = []
            for method in delegateMethods {
                let logic = KoRegroupDelegateHardcodedStub.matches(
                    methodName: method.name,
                    signatureText: method.signatureText,
                    sourceText: method.sourceText
                ) ? nil : extractLogicMethod(from: method.bodyText)
                systemMethods.append(
                    KoRegroupDelegateMethodPlan(
                        protocolName: protocols.first ?? "NSObject",
                        methodName: method.name,
                        signatureText: method.signatureText,
                        sourceText: method.sourceText,
                        logicMethod: logic,
                        comment: method.sourceText.contains("regroup:") ? "// regroup: delegate callback" : nil
                    )
                )
            }

            result.append(
                KoRegroupDelegateClassPlan(
                    className: className,
                    fileName: url.lastPathComponent,
                    protocols: protocols,
                    koSingletonName: "ko_shared",
                    koKernelPropertyName: kernelProp,
                    initParamName: initParam,
                    koKernelHolderName: holderName,
                    systemMethods: systemMethods,
                    imports: parseImports(from: source)
                )
            )
        }
        return result
    }

    private static func extractLogicMethod(from body: String) -> String? {
        guard let regex = try? NSRegularExpression(pattern: #"\.(ko_[A-Za-z0-9_]+)\("#) else { return nil }
        let ns = body as NSString
        var last: String?
        for match in regex.matches(in: body, range: NSRange(location: 0, length: ns.length)) {
            guard match.numberOfRanges > 1, let range = Range(match.range(at: 1), in: body) else { continue }
            last = String(body[range])
        }
        return last
    }

    private static func findFile(containing className: String, in directory: URL) -> URL? {
        guard let urls = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ) else { return nil }
        for url in urls where url.pathExtension == "swift" {
            guard let text = try? String(contentsOf: url, encoding: .utf8),
                  text.contains("\(className)")
            else { continue }
            return url
        }
        return nil
    }
}
