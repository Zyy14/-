import SwiftParser
import SwiftSyntax

final class KoRegroupMethodExtractor: SyntaxVisitor {
    private let file: String
    private var methods: [KoRegroupExtractedMethod] = []
    private var extensionStack: [String] = []
    private var protocolStack: [String] = []
    private var protocolDefinitionStack: [String] = []

    private var containerStack: [String] = []

    init(file: String) {
        self.file = file
        super.init(viewMode: .sourceAccurate)
    }

    func extract(tree: SourceFileSyntax) -> [KoRegroupExtractedMethod] {
        methods = []
        walk(tree)
        return methods
    }

    override func visit(_ node: ClassDeclSyntax) -> SyntaxVisitorContinueKind {
        containerStack.append(node.name.text)
        return .visitChildren
    }

    override func visitPost(_ node: ClassDeclSyntax) {
        _ = containerStack.popLast()
    }

    override func visit(_ node: StructDeclSyntax) -> SyntaxVisitorContinueKind {
        containerStack.append(node.name.text)
        return .visitChildren
    }

    override func visitPost(_ node: StructDeclSyntax) {
        _ = containerStack.popLast()
    }

    override func visit(_ node: EnumDeclSyntax) -> SyntaxVisitorContinueKind {
        containerStack.append(node.name.text)
        return .visitChildren
    }

    override func visitPost(_ node: EnumDeclSyntax) {
        _ = containerStack.popLast()
    }

    override func visit(_ node: ProtocolDeclSyntax) -> SyntaxVisitorContinueKind {
        protocolDefinitionStack.append(node.name.text)
        return .visitChildren
    }

    override func visitPost(_ node: ProtocolDeclSyntax) {
        _ = protocolDefinitionStack.popLast()
    }

    override func visit(_ node: ExtensionDeclSyntax) -> SyntaxVisitorContinueKind {
        extensionStack.append(node.extendedType.trimmedDescription)
        if let inheritance = node.inheritanceClause {
            for inherited in inheritance.inheritedTypes {
                let typeName = inherited.type.trimmedDescription
                if typeName.hasSuffix("Delegate") || typeName.hasSuffix("Observer") || typeName == "WKScriptMessageHandler" {
                    protocolStack.append(typeName)
                    break
                }
            }
        }
        return .visitChildren
    }

    override func visitPost(_ node: ExtensionDeclSyntax) {
        _ = extensionStack.popLast()
        if node.inheritanceClause != nil {
            _ = protocolStack.popLast()
        }
    }

    override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
        let name = node.name.text
        guard name.hasPrefix("ko_") || !protocolStack.isEmpty else {
            return .skipChildren
        }

        let attributes = attributeNames(from: node.attributes)
        let availabilityAttributes = KoAvailabilitySupport.availabilityAttributes(from: node.attributes)
        let modifiers = node.modifiers.map { $0.name.text }
        let isProtocol = !protocolDefinitionStack.isEmpty
            || (!protocolStack.isEmpty && !name.hasPrefix("ko_"))
        guard isProtocol || name.hasPrefix("ko_") else { return .skipChildren }

        let params = node.signature.parameterClause.parameters.map { parseParam($0) }
        let returnTypeText = node.signature.returnClause.map { $0.type.trimmedDescription }
        let bodyText = node.body?.description ?? ""
        let signatureText = node.signature.description
        let localNames = KoLocalNameCollector.collect(from: node.body)
        let needsKernel = detectKernelInstanceNeed(bodyText: bodyText, name: name)
        let extendedType = extensionStack.last ?? containerStack.last
        let inExtension = extensionStack.last != nil

        methods.append(
            KoRegroupExtractedMethod(
                name: name,
                uniqueKey: isProtocol ? "\(protocolStack.last ?? "")::\(signatureText)" : name,
                file: file,
                sourceText: node.description,
                signatureText: signatureText,
                bodyText: bodyText,
                params: params,
                returnTypeText: returnTypeText,
                localNames: localNames,
                isProtocolRequirement: isProtocol,
                protocolName: isProtocol ? (protocolDefinitionStack.last ?? protocolStack.last) : nil,
                needsKernelInstance: needsKernel,
                hasObjcAttribute: attributes.contains("objc"),
                availabilityAttributes: availabilityAttributes,
                isOverride: modifiers.contains("override"),
                extendedType: extendedType,
                inExtension: inExtension
            )
        )
        return .skipChildren
    }

    private func detectKernelInstanceNeed(bodyText: String, name: String) -> Bool {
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

    private func parseParam(_ param: FunctionParameterSyntax) -> KoParamSpec {
        let first = param.firstName
        let label = first.tokenKind == .wildcard ? "_" : first.text
        let name = param.secondName?.text ?? first.text
        return KoParamSpec(
            label: label,
            name: name,
            typeText: param.type.trimmedDescription,
            defaultValue: param.defaultValue?.value.trimmedDescription,
            isSynthetic: false,
            isClosure: isClosureParameter(param),
            isInout: isInoutParameter(param),
            useStatements: []
        )
    }

    private func isInoutParameter(_ param: FunctionParameterSyntax) -> Bool {
        for modifier in param.modifiers {
            if modifier.name.text == "inout" { return true }
        }
        return param.type.trimmedDescription.hasPrefix("inout ")
    }

    private func isClosureParameter(_ param: FunctionParameterSyntax) -> Bool {
        let typeText = param.type.trimmedDescription
        if typeText.hasSuffix(")?") { return false }
        if attributeNames(from: param.attributes).contains(where: { $0.contains("escaping") }) {
            return true
        }
        if param.type.is(AttributedTypeSyntax.self) || param.type.is(FunctionTypeSyntax.self) {
            return true
        }
        return typeText.contains("->")
    }

    private func attributeNames(from list: AttributeListSyntax) -> [String] {
        list.compactMap { element in
            guard case let .attribute(attr) = element else { return nil }
            let name = attr.attributeName.trimmedDescription
            if let paren = name.firstIndex(of: "(") {
                return String(name[..<paren])
            }
            return name
        }
    }
}

private extension SyntaxProtocol {
    var trimmedDescription: String {
        description.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
