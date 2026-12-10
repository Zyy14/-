import SwiftParser
import SwiftSyntax

final class KoParamMethodCollector: SyntaxVisitor {
    private var methods: [InternalMethod] = []
    private var excludedMethodNames: Set<String> = KoParamTransformExclusions.methodNames

    init() {
        super.init(viewMode: .sourceAccurate)
    }

    func collect(
        tree: SourceFileSyntax,
        file: String,
        excludedNames: Set<String> = KoParamTransformExclusions.methodNames
    ) -> [KoCollectedMethod] {
        methods = []
        excludedMethodNames = excludedNames
        walk(tree)
        return methods.map {
            KoCollectedMethod(
                name: $0.name,
                file: file,
                params: $0.params,
                localNames: $0.localNames,
                hasObjcAttribute: $0.hasObjcAttribute,
                isOverride: $0.isOverride,
                isStatic: $0.isStatic
            )
        }
    }

    override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
        let name = node.name.text
        guard name.hasPrefix("ko_"), !name.hasPrefix("ko_objc_"), !name.hasSuffix("Impl"),
              !excludedMethodNames.contains(name) else {
            return .skipChildren
        }

        let attributes = attributeNames(from: node.attributes)
        let modifiers = node.modifiers.map { $0.name.text }
        let isStatic = modifiers.contains("static")
        let params = node.signature.parameterClause.parameters.map { parseParam($0) }
        let localNames = KoLocalNameCollector.collect(from: node.body)

        methods.append(
            InternalMethod(
                name: name,
                params: params,
                localNames: localNames,
                hasObjcAttribute: attributes.contains("objc"),
                isOverride: modifiers.contains("override"),
                isStatic: isStatic
            )
        )
        return .skipChildren
    }

    private struct InternalMethod {
        let name: String
        let params: [KoParamSpec]
        let localNames: Set<String>
        let hasObjcAttribute: Bool
        let isOverride: Bool
        let isStatic: Bool
    }

    private func parseParam(_ param: FunctionParameterSyntax) -> KoParamSpec {
        let first = param.firstName
        let label: String
        if first.tokenKind == .wildcard {
            label = "_"
        } else {
            label = first.text
        }

        let name = param.secondName?.text ?? first.text
        let typeText = param.type.trimmedDescription
        let defaultValue = param.defaultValue?.value.trimmedDescription
        let isClosure = isClosureParameter(param)

        return KoParamSpec(
            label: label,
            name: name,
            typeText: typeText,
            defaultValue: defaultValue,
            isSynthetic: false,
            isClosure: isClosure,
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
