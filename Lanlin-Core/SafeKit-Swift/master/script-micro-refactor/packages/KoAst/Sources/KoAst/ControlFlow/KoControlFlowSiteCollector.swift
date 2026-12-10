import SwiftParser
import SwiftSyntax

enum KoControlFlowSiteCollector {
    static func collect(from file: KoSourceFile) -> [KoControlFlowSite] {
        let tree = KoSyntaxParser.parse(file: file)
        let converter = SourceLocationConverter(fileName: file.relativePath, tree: tree)
        let visitor = Visitor(file: file, converter: converter)
        visitor.walk(tree)
        return visitor.sites
    }

    private final class Visitor: SyntaxVisitor {
        private let file: KoSourceFile
        private let converter: SourceLocationConverter
        private(set) var sites: [KoControlFlowSite] = []
        private var currentMethod = ""
        private var ifDepth = 0
        private var guardDepth = 0
        private var methodStack: [String] = []
        private var returnTypeStack: [String?] = []

        init(file: KoSourceFile, converter: SourceLocationConverter) {
            self.file = file
            self.converter = converter
            super.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: FunctionDeclSyntax) -> SyntaxVisitorContinueKind {
            let name = node.name.text
            let isKo = name.hasPrefix("ko_") && !name.hasPrefix("ko_objc_")
            let isOverride = node.modifiers.contains { $0.name.text == "override" }
            guard isKo || isOverride else { return .skipChildren }
            methodStack.append(name)
            currentMethod = name
            returnTypeStack.append(node.signature.returnClause?.type.trimmedDescription)
            return .visitChildren
        }

        override func visitPost(_ node: FunctionDeclSyntax) {
            let name = node.name.text
            let isKo = name.hasPrefix("ko_") && !name.hasPrefix("ko_objc_")
            let isOverride = node.modifiers.contains { $0.name.text == "override" }
            guard isKo || isOverride else { return }
            _ = methodStack.popLast()
            _ = returnTypeStack.popLast()
            currentMethod = methodStack.last ?? ""
        }

        override func visit(_ node: IfExprSyntax) -> SyntaxVisitorContinueKind {
            guard !currentMethod.isEmpty else { return .visitChildren }
            guard KoControlFlowIfAnalysis.isRootOfIfChain(node) else { return .skipChildren }
            guard !KoControlFlowSafety.isTransformedIf(node) else { return .skipChildren }

            guard !KoControlFlowIfAnalysis.losesBindingScope(root: node) else { return .skipChildren }

            let depth = ifDepth
            ifDepth += 1
            defer { ifDepth -= 1 }

            let branches = KoControlFlowIfAnalysis.flattenBranches(node)
            appendSite(
                construct: .ifChain,
                kind: KoControlFlowIfAnalysis.siteKind(branches: branches),
                node: node,
                depth: depth,
                branches: branches,
                conditionCount: node.conditions.count,
                endOffset: node.endPositionBeforeTrailingTrivia.utf8Offset
            )
            return .skipChildren
        }

        override func visit(_ node: GuardStmtSyntax) -> SyntaxVisitorContinueKind {
            guard !currentMethod.isEmpty else { return .visitChildren }
            guard !KoControlFlowSafety.isTransformedGuard(node) else { return .skipChildren }
            guard let item = node.parent?.as(CodeBlockItemSyntax.self),
                  let list = KoControlFlowSyntaxExtract.enclosingBlockItemList(for: item)
            else { return .skipChildren }

            let depth = guardDepth
            guardDepth += 1
            defer { guardDepth -= 1 }

            let tailItems = KoControlFlowGuardAnalysis.tailItems(after: item, in: list)
            let tailSources = tailItems.map(\.trimmedDescription)
            let elseBody = node.body.statements.trimmedDescription
            let hasBinding = KoControlFlowGuardAnalysis.hasOptionalBinding(node.conditions)
            let kind: KoControlFlowSiteKind = hasBinding ? .guardBinding : .guardBool
            let branches = [
                KoControlFlowBranch(
                    conditionText: node.conditions.trimmedDescription,
                    bodySource: "",
                    bodyLineCount: 0
                ),
            ]
            let guardEndOffset = node.endPositionBeforeTrailingTrivia.utf8Offset
            let endOffset = KoControlFlowGuardAnalysis.endUtf8Offset(guardNode: node, tailItems: tailItems)

            appendSite(
                construct: .guardStmt(
                    elseBody: elseBody,
                    tailSources: tailSources,
                    guardUtf8EndOffset: guardEndOffset
                ),
                kind: kind,
                node: node,
                depth: depth,
                branches: branches,
                conditionCount: node.conditions.count,
                endOffset: endOffset
            )
            return .skipChildren
        }

        override func visit(_ node: SwitchExprSyntax) -> SyntaxVisitorContinueKind {
            guard !currentMethod.isEmpty else { return .visitChildren }
            guard KoControlFlowSwitchAnalysis.isEligibleSwitch(node) else { return .skipChildren }
            guard KoControlFlowSwitchAnalysis.isSimpleSubject(node.subject) else { return .skipChildren }

            let branches = KoControlFlowSwitchAnalysis.flattenCases(node)
            guard branches.count >= 2 else { return .skipChildren }

            appendSite(
                construct: .switchExpr(subject: node.subject.trimmedDescription),
                kind: .switchStmt,
                node: node,
                depth: ifDepth,
                branches: branches,
                conditionCount: branches.count,
                endOffset: node.endPositionBeforeTrailingTrivia.utf8Offset
            )
            return .skipChildren
        }

        private func appendSite(
            construct: KoControlFlowConstruct,
            kind: KoControlFlowSiteKind,
            node: some SyntaxProtocol,
            depth: Int,
            branches: [KoControlFlowBranch],
            conditionCount: Int,
            endOffset: Int
        ) {
            let startLine = node.startLocation(converter: converter).line
            let utf8Offset = node.positionAfterSkippingLeadingTrivia.utf8Offset
            let site = KoControlFlowSite(
                id: "\(file.relativePath):\(utf8Offset)",
                filePath: file.relativePath,
                methodName: currentMethod,
                returnTypeText: returnTypeStack.last ?? nil,
                construct: construct,
                kind: kind,
                depth: depth,
                startLine: startLine,
                utf8Offset: utf8Offset,
                utf8EndOffset: endOffset,
                branches: branches,
                conditionCount: conditionCount
            )
            sites.append(site)
        }
    }
}
