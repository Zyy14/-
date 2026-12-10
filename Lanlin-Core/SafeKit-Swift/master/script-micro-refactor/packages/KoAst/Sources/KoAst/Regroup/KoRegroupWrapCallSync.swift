import Foundation
import SwiftSyntax

/// regroup phase=wrap：将 `ko_x(...)` 调用改为 `ko_xNew(..., 合成参)`；`ko_xNew` 内部对 `ko_x` 的调用不改写。
enum KoRegroupWrapCallSync {
    /// func-wrapper 调用点 sync 用的 plan（`originalParams` = 原 `ko_x` 声明）。
    static func transformPlan(for route: KoRegroupMethodRoute) -> KoParamTransformPlan? {
        guard route.wrapStyle == .newWrapper,
              let mapping = KoParamArgumentMapping.recordNewWrapper(route: route)
        else { return nil }
        let publicParams = KoParamCallArgumentBuilder.mergedPublicParams(
            originalParams: route.originalParams,
            syntheticParams: route.syntheticParams
        )
        return KoParamTransformPlan(
            methodName: route.methodName,
            originalParams: route.originalParams,
            params: publicParams,
            mode: .augment,
            isStatic: route.form == .staticMethods,
            isPriorityBatch: false,
            unwrapStatements: [],
            wrappedSourceParams: [],
            argumentMapping: mapping
        )
    }

    static func sync(
        source: String,
        fileName: String,
        redirects: [String: String],
        routing: [String: KoRegroupMethodRoute]
    ) -> String {
        guard !redirects.isEmpty else { return source }
        let trimmed = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return source }
        let file = KoSourceFile(
            url: URL(fileURLWithPath: fileName),
            relativePath: fileName,
            text: source
        )
        var tree = KoSyntaxParser.parse(file: file)
        tree = KoRegroupWrapCallRewriter(
            sourceFile: file,
            redirects: redirects,
            routing: routing
        ).visit(tree)
        return KoRegroupSyntaxEmitter.emitSourceFile(tree)
    }

    /// 单次 parse：先改调 `ko_xNew`，再按 routing catalog 修正 stale 前缀。
    static func syncWithRoutingCatalog(
        source: String,
        fileName: String,
        redirects: [String: String],
        wrapRouting: [String: KoRegroupMethodRoute],
        routingCatalog: [String: KoRegroupMethodRoute]
    ) -> String {
        let trimmed = source.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return source }
        let file = KoSourceFile(
            url: URL(fileURLWithPath: fileName),
            relativePath: fileName,
            text: source
        )
        var tree = KoSyntaxParser.parse(file: file)
        if !redirects.isEmpty {
            tree = KoRegroupWrapCallRewriter(
                sourceFile: file,
                redirects: redirects,
                routing: wrapRouting
            ).visit(tree)
        }
        if !routingCatalog.isEmpty {
            tree = KoRegroupCallRewriter(sourceFile: file, routing: routingCatalog).visit(tree)
        }
        return KoRegroupSyntaxEmitter.emitSourceFile(tree)
    }

    /// 仅扫描可能含 redirect 原方法名或 stale `KoRXXX.ko_` 前缀的文件。
    static func candidateFiles(
        from files: [KoSourceFile],
        redirects: [String: String]
    ) -> [KoSourceFile] {
        guard !redirects.isEmpty else { return files.filter { mightNeedRoutingResync($0.text) } }
        let keys = redirects.keys
        return files.filter { file in
            if mightNeedRoutingResync(file.text) { return true }
            return keys.contains { file.text.contains("\($0)(") }
        }
    }

    private static func mightNeedRoutingResync(_ source: String) -> Bool {
        guard source.contains("KoR"), source.contains(".ko_") else { return false }
        guard let regex = try? NSRegularExpression(pattern: #"KoR[A-F0-9]+_\d+\.ko_"#) else { return false }
        let range = NSRange(source.startIndex..., in: source)
        return regex.firstMatch(in: source, range: range) != nil
    }

    static func syncDirectory(
        _ directory: URL,
        redirects: [String: String],
        routing: [String: KoRegroupMethodRoute]
    ) throws -> Int {
        guard !redirects.isEmpty else { return 0 }
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter { $0.pathExtension == "swift" }
        var modified = 0
        for url in urls {
            let source = try String(contentsOf: url, encoding: .utf8)
            let updated = sync(
                source: source,
                fileName: url.lastPathComponent,
                redirects: redirects,
                routing: routing
            )
            guard updated != source else { continue }
            try updated.write(to: url, atomically: true, encoding: .utf8)
            modified += 1
        }
        return modified
    }
}

final class KoRegroupWrapCallRewriter: KoSyntaxRewriterBase {
    private let redirects: [String: String]
    private let routing: [String: KoRegroupMethodRoute]
    private var currentFunctionName: String?

    init(
        sourceFile: KoSourceFile,
        redirects: [String: String],
        routing: [String: KoRegroupMethodRoute]
    ) {
        self.redirects = redirects
        self.routing = routing
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
        let previous = currentFunctionName
        currentFunctionName = node.name.text
        let result = super.visit(node)
        currentFunctionName = previous
        return result
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        var current = node
        if let rewritten = rewriteCallIfNeeded(node) {
            current = rewritten
        }
        return super.visit(current)
    }

    private func rewriteCallIfNeeded(_ node: FunctionCallExprSyntax) -> FunctionCallExprSyntax? {
        let methodName: String? = {
            if let member = node.calledExpression.as(MemberAccessExprSyntax.self) {
                return member.declName.baseName.text
            }
            if let ref = node.calledExpression.as(DeclReferenceExprSyntax.self) {
                return ref.baseName.text
            }
            return nil
        }()
        guard let methodName,
              methodName.hasPrefix("ko_"),
              !methodName.hasPrefix("ko_objc_"),
              !methodName.hasSuffix("Impl"),
              let wrapTarget = wrapTarget(for: methodName)
        else { return nil }

        let wrapperName = wrapTarget.wrapperName
        let route = wrapTarget.route
        if currentFunctionName == wrapperName { return nil }
        if wrapTarget.needsRedirect, currentFunctionName == methodName { return nil }

        guard node.calledExpression.is(MemberAccessExprSyntax.self)
            || node.calledExpression.is(DeclReferenceExprSyntax.self)
        else { return nil }

        let call = wrapTarget.needsRedirect
            ? redirectCallee(node, wrapperName: wrapperName, route: route)
            : node
        return rewriteNewWrapperCall(call, route: route)
    }

    /// `ko_x` → `ko_xNew`，或已是 `ko_xNew` 但实参未 sync 的调用点。
    private func wrapTarget(for methodName: String) -> (wrapperName: String, route: KoRegroupMethodRoute, needsRedirect: Bool)? {
        if let wrapperName = redirects[methodName], let route = routing[wrapperName] {
            return (wrapperName, route, true)
        }
        if redirects.values.contains(methodName), let route = routing[methodName] {
            return (methodName, route, false)
        }
        return nil
    }

    private func redirectCallee(
        _ node: FunctionCallExprSyntax,
        wrapperName: String,
        route: KoRegroupMethodRoute
    ) -> FunctionCallExprSyntax {
        if let member = node.calledExpression.as(MemberAccessExprSyntax.self) {
            let prefix = member.base?.trimmedDescription
            if prefix == route.accessPath {
                let newDecl = member.declName.with(\.baseName, .identifier(wrapperName))
                return node.with(\.calledExpression, ExprSyntax(member.with(\.declName, newDecl)))
            }
            return node.with(\.calledExpression, parseCallee(method: wrapperName, prefix: route.accessPath))
        }
        if node.calledExpression.as(DeclReferenceExprSyntax.self) != nil {
            return node.with(\.calledExpression, parseCallee(method: wrapperName, prefix: route.accessPath))
        }
        return node
    }

    private func rewriteNewWrapperCall(
        _ node: FunctionCallExprSyntax,
        route: KoRegroupMethodRoute
    ) -> FunctionCallExprSyntax {
        guard route.wrapStyle == .newWrapper,
              let plan = KoRegroupWrapCallSync.transformPlan(for: route),
              let mapping = plan.argumentMapping
        else {
            return injectSyntheticArgs(node, route: route)
        }
        switch KoArgumentMapper.mapMappedCall(node, plan: plan, mapping: mapping) {
        case .rewritten(let rewritten):
            return rewritten
        case .unchanged, .failed:
            let withSynthetics = injectSyntheticArgs(node, route: route)
            switch KoArgumentMapper.mapMappedCall(withSynthetics, plan: plan, mapping: mapping) {
            case .rewritten(let rewritten):
                return rewritten
            case .unchanged, .failed:
                return withSynthetics
            }
        }
    }

    private func isClosureLike(_ spec: KoParamSpec) -> Bool {
        spec.isClosure || spec.typeText.contains("->")
    }

    private func matchesArg(_ arg: LabeledExprSyntax, param: KoParamSpec) -> Bool {
        if param.label == "_" {
            return arg.label == nil
        }
        if arg.label == nil {
            return param.label == param.name
        }
        return arg.label?.text == param.label
    }

    /// 与 `buildSignature` 一致：合成参插在常规参数之后、闭包参数之前。
    private func syntheticInsertIndex(
        args: [LabeledExprSyntax],
        originalParams: [KoParamSpec],
        hasTrailingClosure: Bool
    ) -> Int {
        if hasTrailingClosure { return args.count }
        var paramIndex = 0
        var argIndex = 0
        while paramIndex < originalParams.count {
            let param = originalParams[paramIndex]
            if argIndex < args.count, matchesArg(args[argIndex], param: param) {
                if isClosureLike(param) { return argIndex }
                argIndex += 1
                paramIndex += 1
                continue
            }
            if param.defaultValue != nil {
                if isClosureLike(param) { return argIndex }
                paramIndex += 1
                continue
            }
            if argIndex >= args.count {
                if isClosureLike(param) { return argIndex }
                break
            }
            if isClosureLike(param) { return argIndex }
            argIndex += 1
            paramIndex += 1
        }
        return argIndex
    }

    private func injectSyntheticArgs(
        _ node: FunctionCallExprSyntax,
        route: KoRegroupMethodRoute
    ) -> FunctionCallExprSyntax {
        guard !route.syntheticParams.isEmpty else { return node }
        let publicParams = KoParamCallArgumentBuilder.mergedPublicParams(
            originalParams: route.originalParams,
            syntheticParams: route.syntheticParams
        )
        var args = Array(node.arguments)
        let existingLabels = Set(args.compactMap { $0.label?.text })
        var toInsert: [KoParamSpec] = []
        for spec in route.syntheticParams {
            if !spec.isUnlabeled, spec.label != "_", existingLabels.contains(spec.label) { continue }
            if existingLabels.contains(spec.name) { continue }
            toInsert.append(spec)
        }
        guard !toInsert.isEmpty else { return node }

        let insertAt = syntheticInsertIndex(
            args: args,
            originalParams: route.originalParams,
            hasTrailingClosure: node.trailingClosure != nil
        )

        var merged: [LabeledExprSyntax] = []
        merged.append(contentsOf: args.prefix(insertAt))
        for (index, spec) in toInsert.enumerated() {
            let labelToken: TokenSyntax? = {
                if spec.isUnlabeled || spec.label == "_" { return nil }
                return .identifier(spec.label)
            }()
            let expr = KoParamSyntaxFactory.parseExpr(spec.defaultValue ?? "0")
            let hasFollowing = index < toInsert.count - 1 || insertAt < args.count
            merged.append(
                LabeledExprSyntax(
                    label: labelToken,
                    colon: labelToken != nil ? .colonToken() : nil,
                    expression: expr,
                    trailingComma: hasFollowing ? .commaToken() : nil
                )
            )
        }
        merged.append(contentsOf: args.suffix(from: insertAt))
        for index in merged.indices where index < merged.count - 1 {
            merged[index] = merged[index].with(\.trailingComma, .commaToken())
        }

        var updated = node.with(\.arguments, LabeledExprListSyntax(merged))
        if updated.leftParen == nil {
            updated = updated.with(\.leftParen, .leftParenToken()).with(\.rightParen, .rightParenToken())
        }
        return updated
    }

    private func parseCallee(method: String, prefix: String) -> ExprSyntax {
        if let base = KoRegroupExprParser.parse(prefix) {
            return ExprSyntax(
                MemberAccessExprSyntax(
                    base: base,
                    declName: DeclReferenceExprSyntax(baseName: .identifier(method))
                )
            )
        }
        return ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier(method)))
    }
}
