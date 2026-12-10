import Foundation
import SwiftSyntax

/// Protocol-typed kernel holders cannot use default argument values from concrete types; insert them at call sites.
enum KoRegroupProtocolHolderCallSync {
    static func sync(
        source: String,
        fileName: String,
        protocolHolderClasses: [KoRegroupClassPlan]
    ) -> String {
        let catalog = buildCatalog(from: protocolHolderClasses)
        guard !catalog.isEmpty else { return source }
        let trimmed = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return source }
        let file = KoSourceFile(
            url: URL(fileURLWithPath: fileName),
            relativePath: fileName,
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = KoRegroupProtocolHolderCallRewriter(
            sourceFile: file,
            catalog: catalog
        )
        let rewritten = rewriter.visit(tree)
        return KoRegroupSyntaxEmitter.emitSourceFile(rewritten)
    }

    static func injectDefaultArgs(
        _ call: FunctionCallExprSyntax,
        params: [KoParamSpec]
    ) -> FunctionCallExprSyntax? {
        let regular = params.filter { !$0.isClosure && !$0.typeText.contains("->") }
        guard !regular.isEmpty else { return nil }

        var providedLabels = Set(call.arguments.compactMap { $0.label?.text })
        if call.trailingClosure != nil {
            for spec in params where spec.isClosure || spec.typeText.contains("->") {
                let label = spec.label == "_" ? spec.name : spec.label
                providedLabels.insert(label)
            }
        }

        let missing = regular.filter { spec in
            guard let defaultValue = spec.defaultValue, !defaultValue.isEmpty else { return false }
            let label = spec.label == "_" ? spec.name : spec.label
            return !providedLabels.contains(label) && !providedLabels.contains(spec.name)
        }
        guard !missing.isEmpty else { return nil }

        var remaining = Array(call.arguments)
        var explicitArgs: [LabeledExprSyntax] = []
        var trailingClosure = call.trailingClosure

        for spec in params {
            if spec.isClosure || spec.typeText.contains("->") {
                if let trailing = trailingClosure {
                    explicitArgs.append(
                        KoParamSyntaxFactory.makeCallArgument(
                            for: spec,
                            expression: ExprSyntax(trailing)
                        )
                    )
                    trailingClosure = nil
                    continue
                }
                if let index = remaining.firstIndex(where: { matchesCallArg($0, param: spec) }) {
                    explicitArgs.append(remaining.remove(at: index))
                }
                continue
            }
            if let index = remaining.firstIndex(where: { matchesCallArg($0, param: spec) }) {
                explicitArgs.append(remaining.remove(at: index))
            } else if let defaultValue = spec.defaultValue, !defaultValue.isEmpty {
                explicitArgs.append(
                    KoParamSyntaxFactory.makeCallArgument(
                        for: spec,
                        expression: KoParamSyntaxFactory.parseExpr(defaultValue)
                    )
                )
            }
        }
        explicitArgs.append(contentsOf: remaining)

        if explicitArgs.count > 1 {
            for index in 0..<(explicitArgs.count - 1) {
                explicitArgs[index] = explicitArgs[index].with(\.trailingComma, .commaToken(trailingTrivia: .space))
            }
        }

        var result = call.with(\.arguments, LabeledExprListSyntax(explicitArgs))
        result = result.with(\.trailingClosure, trailingClosure)
        if !explicitArgs.isEmpty, result.leftParen == nil {
            result = result.with(\.leftParen, .leftParenToken())
            result = result.with(\.rightParen, .rightParenToken())
        }
        return result
    }

    private static func matchesCallArg(_ arg: LabeledExprSyntax, param: KoParamSpec) -> Bool {
        if param.label == "_" || param.isUnlabeled {
            return arg.label == nil
        }
        if let label = arg.label?.text {
            return label == param.label || label == param.name
        }
        return false
    }

    private static func buildCatalog(
        from classes: [KoRegroupClassPlan]
    ) -> [String: [String: [KoParamSpec]]] {
        var catalog: [String: [String: [KoParamSpec]]] = [:]
        for plan in classes {
            guard let holder = plan.koKernelHolderName else { continue }
            var methods: [String: [KoParamSpec]] = [:]
            for methodPlan in plan.methods where KoRegroupProtocolHolder.publishes(methodPlan, in: plan) {
                let params = methodPlan.method.params
                guard params.contains(where: { $0.defaultValue != nil }) else { continue }
                methods[methodPlan.method.name] = params
            }
            if !methods.isEmpty {
                catalog[holder] = methods
            }
        }
        return catalog
    }

    static func kernelProtocolCallTarget(
        _ callee: ExprSyntax
    ) -> (holder: String, method: String)? {
        guard let member = callee.as(MemberAccessExprSyntax.self) else { return nil }
        let method = member.declName.baseName.text
        guard method.hasPrefix("ko_"), let holderMember = member.base?.as(MemberAccessExprSyntax.self) else {
            return nil
        }
        let holder = holderMember.declName.baseName.text
        guard holder.hasPrefix("ko_"),
              let sharedMember = holderMember.base?.as(MemberAccessExprSyntax.self),
              sharedMember.declName.baseName.text == "ko_shared",
              sharedMember.base?.trimmedDescription == "KoKernel"
        else { return nil }
        return (holder, method)
    }
}

private final class KoRegroupProtocolHolderCallRewriter: KoSyntaxRewriterBase {
    private let catalog: [String: [String: [KoParamSpec]]]

    init(sourceFile: KoSourceFile, catalog: [String: [String: [KoParamSpec]]]) {
        self.catalog = catalog
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        guard let (holder, method) = KoRegroupProtocolHolderCallSync.kernelProtocolCallTarget(
            ExprSyntax(node.calledExpression)
        ),
              let params = catalog[holder]?[method],
              let rewritten = KoRegroupProtocolHolderCallSync.injectDefaultArgs(node, params: params)
        else {
            return super.visit(node)
        }
        return super.visit(rewritten)
    }
}
