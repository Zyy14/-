import Foundation
import SwiftSyntax

/// P2：容器文件 holder 属性 / init 赋值 / init 内调用改写（AST）。
enum KoRegroupContainerSyntaxPatcher {
    static func patch(source: String, patch: KoRegroupContainerPatch, plan: KoRegroupPlan) -> String {
        guard !patch.holderAssignments.isEmpty else { return source }
        let lines = KoRegroupContainerPatchLines.build(patch: patch, source: source)
        guard !lines.props.isEmpty || !lines.inits.isEmpty else {
            return KoRegroupKernelInitSyntaxRewriter.rewriteContainerInit(
                source: source,
                plan: plan,
                containerName: patch.containerClassName
            )
        }

        let file = KoSourceFile(
            url: URL(fileURLWithPath: patch.fileName),
            relativePath: patch.fileName,
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = ContainerMemberRewriter(
            sourceFile: file,
            containerName: patch.containerClassName,
            propTexts: lines.props,
            initTexts: lines.inits,
            singletonInitBlock: lines.singletonInitBlock
        )
        var text = rewriter.visit(tree).description
        text = KoRegroupNestedWrapperFixer.repair(text)
        text = KoRegroupKernelInitSyntaxRewriter.rewriteContainerInit(
            source: text,
            plan: plan,
            containerName: patch.containerClassName
        )
        if patch.containerClassName == "KoKernel" {
            text = KoRegroupKernelPatcher.normalizeKernelInit(source: text)
        }
        return text
    }

    static func patchAll(source: String, plan: KoRegroupPlan, containerName: String) -> String {
        var text = source
        for containerPatch in plan.containerPatches where containerPatch.containerClassName == containerName {
            text = patch(source: text, patch: containerPatch, plan: plan)
        }
        if containerName == "KoKernel" {
            for delegate in plan.delegateClasses {
                text = patchDelegateOnKernel(source: text, delegate: delegate)
            }
            text = KoRegroupKernelSyntaxPatcher.finalizeKernelInit(source: text, plan: plan)
            text = KoRegroupKernelPatcher.normalizeKernelInit(source: text)
        }
        return text
    }

    static func insertKoKernelHolders(source: String, propLines: [String], initLines: [String]) -> String {
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoKernel.swift"),
            relativePath: "KoKernel.swift",
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = ContainerMemberRewriter(
            sourceFile: file,
            containerName: "KoKernel",
            propTexts: propLines,
            initTexts: initLines,
            singletonInitBlock: nil
        )
        return rewriter.visit(tree).description
    }

    private static func patchDelegateOnKernel(source: String, delegate: KoRegroupDelegateClassPlan) -> String {
        var props: [String] = []
        var inits: [String] = []
        let propLine = "    var \(delegate.koKernelHolderName): \(delegate.className)!"
        if !source.contains(propLine) { props.append(propLine) }
        let initLine = "        \(delegate.koKernelHolderName) = \(delegate.className)(\(delegate.initParamName): self)"
        if !source.contains(initLine) { inits.append(initLine) }
        guard !props.isEmpty || !inits.isEmpty else { return source }
        return insertKoKernelHolders(source: source, propLines: props, initLines: inits)
    }
}

private struct KoRegroupContainerPatchLines {
    let props: [String]
    let inits: [String]
    let singletonInitBlock: [String]?

    static func build(patch: KoRegroupContainerPatch, source: String) -> KoRegroupContainerPatchLines {
        let lines = source.components(separatedBy: "\n")
        var props: [String] = []
        var inits: [String] = []
        var singletonBlock: [String]?

        for item in patch.holderAssignments {
            let isStaticProp = item.holder.hasPrefix("static ")
            let propName = isStaticProp ? String(item.holder.dropFirst(7)) : item.holder
            let useLazy = !isStaticProp
                && patch.containerClassName != "KoKernel"
                && KoRegroupContainerPatcher.isSingletonHostPublic(lines: lines, containerName: patch.containerClassName)
            let valueType = KoRegroupContainerPatcher.isValueTypeHostPublic(lines: lines, containerName: patch.containerClassName)

            let propLine: String
            if useLazy && valueType {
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
            } else if useLazy {
                propLine = "    lazy var \(propName): \(item.propertyType) = \(item.className)(\(item.initParam): \(item.initArg))"
            } else if isStaticProp {
                propLine = "    static var \(propName): \(item.propertyType)!"
            } else {
                propLine = "    var \(propName): \(item.propertyType)!"
            }

            let propMarker: String
            if useLazy && valueType {
                propMarker = "var \(propName): \(item.propertyType)"
            } else if useLazy {
                propMarker = "lazy var \(propName): \(item.propertyType)"
            } else {
                propMarker = propName + ": \(item.propertyType)"
            }
            if !source.contains(propMarker) {
                props.append(propLine)
            }

            if useLazy { continue }

            let initLine: String
            if item.holder.contains(".") {
                initLine = "        \(item.holder) = \(item.className)(\(item.initParam): \(item.initArg))"
            } else {
                initLine = "        \(propName) = \(item.className)(\(item.initParam): \(item.initArg))"
            }
            if !source.contains(initLine.trimmingCharacters(in: .whitespaces)) {
                inits.append(initLine)
            }
        }

        if !inits.isEmpty,
           KoRegroupContainerPatcher.isSingletonHostPublic(lines: lines, containerName: patch.containerClassName),
           KoRegroupContainerPatcher.findInitLineIndexPublic(in: lines, containerName: patch.containerClassName) == nil,
           KoRegroupContainerPatcher.singletonStaticLetIndexPublic(lines: lines, containerName: patch.containerClassName) != nil
        {
            singletonBlock = KoRegroupContainerPatcher.makeSingletonInitBlockPublic(
                lines: lines,
                containerName: patch.containerClassName,
                assignments: inits
            )
            inits = []
        }

        return KoRegroupContainerPatchLines(props: props, inits: inits, singletonInitBlock: singletonBlock)
    }
}

private final class ContainerMemberRewriter: KoSyntaxRewriterBase {
    private let containerName: String
    private let propTexts: [String]
    private let initTexts: [String]
    private let singletonInitBlock: [String]?

    init(
        sourceFile: KoSourceFile,
        containerName: String,
        propTexts: [String],
        initTexts: [String],
        singletonInitBlock: [String]?
    ) {
        self.containerName = containerName
        self.propTexts = propTexts
        self.initTexts = initTexts
        self.singletonInitBlock = singletonInitBlock
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: ClassDeclSyntax) -> DeclSyntax {
        guard node.name.text == containerName else { return super.visit(node) }
        return DeclSyntax(apply(to: node.memberBlock).map { node.with(\.memberBlock, $0) } ?? node)
    }

    override func visit(_ node: StructDeclSyntax) -> DeclSyntax {
        guard node.name.text == containerName else { return super.visit(node) }
        return DeclSyntax(apply(to: node.memberBlock).map { node.with(\.memberBlock, $0) } ?? node)
    }

    override func visit(_ node: EnumDeclSyntax) -> DeclSyntax {
        guard node.name.text == containerName else { return super.visit(node) }
        return DeclSyntax(apply(to: node.memberBlock).map { node.with(\.memberBlock, $0) } ?? node)
    }

    private func apply(to memberBlock: MemberBlockSyntax) -> MemberBlockSyntax? {
        var members = Array(memberBlock.members)
        var changed = false

        if !propTexts.isEmpty {
            let newMembers = propTexts.flatMap { KoRegroupSyntaxDeclParser.parseMembers($0) }
            guard !newMembers.isEmpty else { return nil }
            if containerName == "KoKernel", let idx = members.firstIndex(where: { isKoShared($0) }) {
                members.insert(contentsOf: newMembers, at: idx + 1)
                changed = true
            } else {
                let staticOnes = newMembers.filter { $0.decl.description.contains("static var") }
                let instanceOnes = newMembers.filter { !$0.decl.description.contains("static var") }
                var insertAt = 0
                if !staticOnes.isEmpty {
                    members.insert(contentsOf: staticOnes, at: 0)
                    insertAt = staticOnes.count
                    changed = true
                }
                if !instanceOnes.isEmpty {
                    members.insert(contentsOf: instanceOnes, at: insertAt)
                    changed = true
                }
            }
        }

        if let block = singletonInitBlock, !block.isEmpty {
            let parsed = block.compactMap { KoRegroupSyntaxDeclParser.parseMemberDecl($0) }
            if let staticIdx = members.firstIndex(where: { $0.decl.description.contains("static let") }) {
                members.insert(contentsOf: parsed, at: staticIdx)
                changed = true
            }
        }

        if !initTexts.isEmpty {
            let stmts = initTexts.compactMap { KoRegroupSyntaxDeclParser.parseStatement($0) }
            if !stmts.isEmpty, appendStatements(stmts, to: &members) {
                changed = true
            }
        }

        return changed ? memberBlock.with(\.members, MemberBlockItemListSyntax(members)) : nil
    }

    private func isKoShared(_ item: MemberBlockItemSyntax) -> Bool {
        item.decl.description.contains("static let ko_shared")
            || item.decl.description.contains("static let shared")
    }

    private func appendStatements(_ stmts: [CodeBlockItemSyntax], to members: inout [MemberBlockItemSyntax]) -> Bool {
        for (idx, member) in members.enumerated() {
            guard let initDecl = member.decl.as(InitializerDeclSyntax.self),
                  isTargetInit(initDecl),
                  var body = initDecl.body
            else { continue }

            var statements = Array(body.statements)
            let insertAt = initInsertIndex(in: statements)
            statements.insert(contentsOf: stmts, at: insertAt)
            body = body.with(\.statements, CodeBlockItemListSyntax(statements))
            members[idx] = member.with(\.decl, DeclSyntax(initDecl.with(\.body, body)))
            return true
        }
        return false
    }

    private func isTargetInit(_ node: InitializerDeclSyntax) -> Bool {
        if containerName == "KoKernel" {
            return node.modifiers.contains { $0.name.text == "override" }
                && node.signature.parameterClause.parameters.isEmpty
        }
        let sig = node.signature.description
        return sig.contains(": KoKernel")
            || (node.modifiers.contains { $0.name.text == "private" } && node.signature.parameterClause.parameters.isEmpty)
    }

    private func initInsertIndex(in statements: [CodeBlockItemSyntax]) -> Int {
        if containerName == "KoKernel" {
            return statements.count
        }
        for (idx, stmt) in statements.enumerated() {
            let text = stmt.item.description
            if text.contains("super.init()") { return idx + 1 }
            if text.contains("self."), text.contains(" = ") { return idx + 1 }
        }
        return min(1, statements.count)
    }
}
