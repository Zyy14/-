import Foundation
import SwiftParser
import SwiftSyntax

/// 扫描 KoR* 中可改为 `static` 的实例方法（不用本类型实例属性、无闭包参数）。
enum KoRegroupInstanceStaticAnalyzer {
    struct NestedHolderLink: Equatable {
        let outerTypeName: String
        let nestedTypeName: String
    }

    static func analyze(directory: URL) -> (
        candidates: [KoRegroupInstanceStaticCandidate],
        holderPropertyTypes: [String: String],
        kernelHostProperties: [String: String],
        nestedHolderLinks: [NestedHolderLink]
    ) {
        let urls = (try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter { $0.pathExtension == "swift" && $0.lastPathComponent.hasPrefix("KoR") }) ?? []

        var candidates: [KoRegroupInstanceStaticCandidate] = []
        var holderPropertyTypes: [String: String] = [:]
        var kernelHostProperties: [String: String] = [:]
        var nestedHolderLinks: [NestedHolderLink] = []
        for (prop, type) in parseKernelHostPropertyTypes(directory: directory) {
            holderPropertyTypes[prop] = type
            kernelHostProperties[prop] = type
        }

        for url in urls.sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) {
            let fileName = url.lastPathComponent
            let source = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            guard !source.isEmpty else { continue }

            let typeNames = KoRegroupTypeBlockExtractor.orderedTypeNames(in: source)
            var propertyNamesByType: [String: Set<String>] = [:]
            for typeName in typeNames {
                guard let block = KoRegroupTypeBlockExtractor.block(source: source, typeName: typeName) else { continue }
                propertyNamesByType[typeName] = parseInstancePropertyNames(in: block)
                for (prop, type) in parseHolderPropertyTypes(in: block) {
                    holderPropertyTypes[prop] = type
                    nestedHolderLinks.append(NestedHolderLink(outerTypeName: typeName, nestedTypeName: type))
                }
            }

            let file = KoSourceFile(url: url, relativePath: fileName, text: source)
            let tree = KoSyntaxParser.parse(file: file)
            let visitor = CandidateVisitor(
                fileName: fileName,
                propertyNamesByType: propertyNamesByType,
                implNamesByType: implNamesByType(in: source, typeNames: typeNames)
            )
            visitor.walk(tree)
            candidates.append(contentsOf: visitor.candidates)
        }

        return (candidates, holderPropertyTypes, kernelHostProperties, nestedHolderLinks)
    }

    private static func implNamesByType(in source: String, typeNames: [String]) -> [String: Set<String>] {
        var result: [String: Set<String>] = [:]
        for typeName in typeNames {
            guard let block = KoRegroupTypeBlockExtractor.block(source: source, typeName: typeName) else { continue }
            var names = Set<String>()
            for line in block.components(separatedBy: "\n") {
                let t = line.trimmingCharacters(in: .whitespaces)
                if t.contains("func ko_"), t.hasSuffix("Impl(") || t.contains("func ko_") && t.contains("Impl(") {
                    if let name = t.split(separator: "(").first?.split(separator: " ").last {
                        names.insert(String(name))
                    }
                }
            }
            result[typeName] = names
        }
        return result
    }

    static func parseInstancePropertyNames(in typeBlock: String) -> Set<String> {
        var names = Set<String>()
        let pattern = #"^\s+(?:(?:private|fileprivate|internal|public)\s+)?(?:(?:lazy|weak|unowned)\s+)*(?:var|let)\s+([A-Za-z_]\w*)"# 
        guard let regex = try? NSRegularExpression(pattern: pattern, options: [.anchorsMatchLines]) else {
            return names
        }
        let range = NSRange(typeBlock.startIndex..., in: typeBlock)
        for match in regex.matches(in: typeBlock, options: [], range: range) {
            guard match.numberOfRanges > 1, let r = Range(match.range(at: 1), in: typeBlock) else { continue }
            let name = String(typeBlock[r])
            if name != "init" { names.insert(name) }
        }
        return names
    }

    static func parseHolderPropertyTypes(in typeBlock: String) -> [String: String] {
        var map: [String: String] = [:]
        let pattern = #"^\s+(?:lazy\s+)?var\s+([A-Za-z_]\w*)\s*:\s*(KoR[A-F0-9_]+)"#
        guard let regex = try? NSRegularExpression(pattern: pattern, options: [.anchorsMatchLines]) else {
            return map
        }
        let range = NSRange(typeBlock.startIndex..., in: typeBlock)
        for match in regex.matches(in: typeBlock, options: [], range: range) {
            guard match.numberOfRanges > 2,
                  let propRange = Range(match.range(at: 1), in: typeBlock),
                  let typeRange = Range(match.range(at: 2), in: typeBlock)
            else { continue }
            map[String(typeBlock[propRange])] = String(typeBlock[typeRange])
        }
        return map
    }

    static func usesSelfReference(bodyText: String) -> Bool {
        bodyText.range(of: #"\bself\b"#, options: .regularExpression) != nil
    }

    static func usesInstanceProperty(bodyText: String, propertyNames: Set<String>) -> Bool {
        if bodyText.contains("self.") || bodyText.contains("self?.") || bodyText.contains("self!") {
            for name in propertyNames {
                if bodyText.contains("self.\(name)") || bodyText.contains("self?.\(name)") {
                    return true
                }
            }
        }
        for name in propertyNames {
            if bodyText.range(of: #"\b\#(name)\."#, options: .regularExpression) != nil {
                return true
            }
        }
        return false
    }

    static func detectKernelInstanceNeed(bodyText: String, name: String) -> Bool {
        if KoRegroupAnchor.kernelStateMethods.contains(name) { return true }
        if KoRegroupAnchor.kernelPropertyRefs.contains(where: { bodyText.contains("self.\($0)") || bodyText.contains("self?.\($0)") }) {
            return true
        }
        let patterns = ["self.ko_get", "self.ko_set", "self.ko_getHost", "self.ko_setHost",
                        "self.ko_attachHost", "self.ko_dict", "self.ko_flag", "self.ko_syncLock",
                        "self.ko_ctxKey", "self.ko_store", "self.ko_hostStores",
                        "self?.ko_get", "self?.ko_set"]
        return patterns.contains(where: { bodyText.contains($0) })
    }

    static func parseKernelHostPropertyTypes(directory: URL) -> [String: String] {
        let url = directory.appendingPathComponent("KoKernel.swift")
        guard let source = try? String(contentsOf: url, encoding: .utf8) else { return [:] }
        var map: [String: String] = [:]
        let pattern = #"var\s+(ko_[A-Za-z0-9_]+)\s*:\s*(KoR[A-Za-z0-9_]+)(?:Protocol)?\!"#
        guard let regex = try? NSRegularExpression(pattern: pattern, options: []) else { return map }
        let range = NSRange(source.startIndex..., in: source)
        for match in regex.matches(in: source, options: [], range: range) {
            guard match.numberOfRanges > 2,
                  let propRange = Range(match.range(at: 1), in: source),
                  let typeRange = Range(match.range(at: 2), in: source)
            else { continue }
            let typeName = String(source[typeRange])
            if isKoRProtocolName(typeName) { continue }
            map[String(source[propRange])] = typeName
        }
        return map
    }

    /// KoKernel 中 `var ko_xxx: KoR…Protocol` 背后的实现类型；改 static 会破坏协议一致性。
    static func isKoRProtocolName(_ name: String) -> Bool {
        name.hasPrefix("KoR") && name.hasSuffix("Protocol")
    }

    static func typeConformsToKoRProtocol(_ inheritedTypes: InheritedTypeListSyntax?) -> Bool {
        guard let inheritedTypes else { return false }
        return inheritedTypes.contains { inherited in
            isKoRProtocolName(inheritedTypeName(inherited.type))
        }
    }

    static func inheritedTypeName(_ type: TypeSyntax) -> String {
        if let ident = type.as(IdentifierTypeSyntax.self) {
            return ident.name.text
        }
        if let member = type.as(MemberTypeSyntax.self) {
            return member.name.text
        }
        return type.trimmedDescription
    }
}

private final class CandidateVisitor: SyntaxVisitor {
    let fileName: String
    let propertyNamesByType: [String: Set<String>]
    let implNamesByType: [String: Set<String>]
    private(set) var candidates: [KoRegroupInstanceStaticCandidate] = []

    private var typeStack: [String] = []
    private var skipTypeStack: [Bool] = []

    init(fileName: String, propertyNamesByType: [String: Set<String>], implNamesByType: [String: Set<String>]) {
        self.fileName = fileName
        self.propertyNamesByType = propertyNamesByType
        self.implNamesByType = implNamesByType
        super.init(viewMode: .sourceAccurate)
    }

    override func visit(_ node: ClassDeclSyntax) -> SyntaxVisitorContinueKind {
        typeStack.append(node.name.text)
        let typeName = node.name.text
        skipTypeStack.append(
            typeName == "KoKernel"
                || KoRegroupInstanceStaticAnalyzer.typeConformsToKoRProtocol(node.inheritanceClause?.inheritedTypes)
        )
        return .visitChildren
    }

    override func visitPost(_ node: ClassDeclSyntax) {
        if !typeStack.isEmpty { typeStack.removeLast() }
        if !skipTypeStack.isEmpty { skipTypeStack.removeLast() }
    }

    override func visit(_ node: StructDeclSyntax) -> SyntaxVisitorContinueKind {
        typeStack.append(node.name.text)
        skipTypeStack.append(
            KoRegroupInstanceStaticAnalyzer.typeConformsToKoRProtocol(node.inheritanceClause?.inheritedTypes)
        )
        return .visitChildren
    }

    override func visitPost(_ node: StructDeclSyntax) {
        if !typeStack.isEmpty { typeStack.removeLast() }
        if !skipTypeStack.isEmpty { skipTypeStack.removeLast() }
    }

    override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
        guard let typeName = typeStack.last else { return .skipChildren }
        if skipTypeStack.last == true { return .skipChildren }
        let name = node.name.text
        guard name.hasPrefix("ko_") else { return .skipChildren }

        let modifiers = node.modifiers.map { $0.name.text }
        if modifiers.contains("static") || modifiers.contains("class") { return .skipChildren }
        if modifiers.contains("override") { return .skipChildren }
        if node.attributes.contains(where: { $0.trimmedDescription.contains("objc") }) { return .skipChildren }
        if name.hasPrefix("ko_objc_") || name.hasSuffix("Impl") { return .skipChildren }
        if implNamesByType[typeName]?.contains(name) == true { return .skipChildren }

        let params = node.signature.parameterClause.parameters
        if params.contains(where: { KoRegroupInstanceStaticAnalyzer.isClosureParameter($0) }) {
            return .skipChildren
        }

        let bodyText = node.body?.description ?? ""
        if KoRegroupInstanceStaticAnalyzer.usesSelfReference(bodyText: bodyText) {
            return .skipChildren
        }
        let propertyNames = propertyNamesByType[typeName] ?? []
        if KoRegroupInstanceStaticAnalyzer.usesInstanceProperty(bodyText: bodyText, propertyNames: propertyNames) {
            return .skipChildren
        }
        if KoRegroupInstanceStaticAnalyzer.detectKernelInstanceNeed(bodyText: bodyText, name: name) {
            return .skipChildren
        }

        candidates.append(
            KoRegroupInstanceStaticCandidate(fileName: fileName, typeName: typeName, methodName: name)
        )
        return .skipChildren
    }
}

extension KoRegroupInstanceStaticAnalyzer {
    static func isClosureParameter(_ param: FunctionParameterSyntax) -> Bool {
        let typeText = param.type.trimmedDescription
        for attr in param.attributes {
            if attr.trimmedDescription.contains("escaping") { return true }
        }
        if param.type.is(AttributedTypeSyntax.self) || param.type.is(FunctionTypeSyntax.self) {
            return true
        }
        return typeText.contains("->")
    }
}

private extension SyntaxProtocol {
    var trimmedDescription: String {
        description.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
