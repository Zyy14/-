import SwiftParser
import SwiftSyntax

final class KoMethodIndexer: KoSyntaxWalker {
    private let skipRules: KoSkipRules
    private let converter: SourceLocationConverter
    private var records: [KoMethodRecord] = []
    private var selectorMethodNames: Set<String> = []
    private var extensionStack: [String?] = []

    init(sourceFile: KoSourceFile, skipRules: KoSkipRules, tree: SourceFileSyntax) {
        self.skipRules = skipRules
        self.converter = SourceLocationConverter(fileName: sourceFile.relativePath, tree: tree)
        super.init(sourceFile: sourceFile)
    }

    func index(tree: SourceFileSyntax) -> [KoMethodRecord] {
        walk(tree)
        return records.map { record in
            guard selectorMethodNames.contains(record.name) else { return record }
            return KoMethodRecord(
                file: record.file,
                name: record.name,
                line: record.line,
                column: record.column,
                isStatic: record.isStatic,
                isPrivate: record.isPrivate,
                attributes: record.attributes,
                modifiers: record.modifiers,
                parameterCount: record.parameterCount,
                inExtension: record.inExtension,
                extendedType: record.extendedType,
                hasSelectorReference: true,
                skipped: record.skipped || skipRules.skipSelectorExpressions,
                skipReason: record.skipReason ?? (skipRules.skipSelectorExpressions ? "selector_reference" : nil)
            )
        }
    }

    override func visit(_ node: ExtensionDeclSyntax) -> SyntaxVisitorContinueKind {
        extensionStack.append(node.extendedType.trimmedDescription)
        return .visitChildren
    }

    override func visitPost(_ node: ExtensionDeclSyntax) {
        _ = extensionStack.popLast()
    }

    override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
        let name = node.name.text
        let attributes = attributeNames(from: node.attributes)
        let modifiers = node.modifiers.map { $0.name.text }
        let location = node.startLocation(converter: converter)
        let isStatic = modifiers.contains("static") || modifiers.contains("class")
        let isPrivate = modifiers.contains("private") || modifiers.contains("fileprivate")
        let extendedType = extensionStack.last ?? nil
        let inExtension = extendedType != nil
        let skip = skipRules.shouldSkipMethod(
            file: sourceFile.relativePath,
            name: name,
            attributes: attributes,
            modifiers: modifiers,
            inExtension: inExtension
        )

        records.append(
            KoMethodRecord(
                file: sourceFile.relativePath,
                name: name,
                line: location.line,
                column: location.column,
                isStatic: isStatic,
                isPrivate: isPrivate,
                attributes: attributes,
                modifiers: modifiers,
                parameterCount: node.signature.parameterClause.parameters.count,
                inExtension: inExtension,
                extendedType: extendedType,
                hasSelectorReference: false,
                skipped: skip.skipped,
                skipReason: skip.reason
            )
        )
        return .visitChildren
    }

    override func visit(_ node: MacroExpansionExprSyntax) -> SyntaxVisitorContinueKind {
        guard node.macroName.text == "selector" else { return .visitChildren }
        collectSelectorNames(from: node.arguments)
        return .visitChildren
    }

    private func collectSelectorNames(from arguments: LabeledExprListSyntax) {
        for argument in arguments {
            collectSelectorName(from: argument.expression)
        }
    }

    private func collectSelectorName(from expression: ExprSyntax) {
        if let member = expression.as(MemberAccessExprSyntax.self) {
            selectorMethodNames.insert(member.declName.baseName.text)
            return
        }
        if let decl = expression.as(DeclReferenceExprSyntax.self) {
            selectorMethodNames.insert(decl.baseName.text)
        }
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
