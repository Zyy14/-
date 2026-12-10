import Foundation
import SwiftSyntax

/// ObjC `#selector` / `addTarget` / `addObserver` AST 改写（P1）。
final class KoRegroupObjcTargetRewriter: KoSyntaxRewriterBase {
    private let objcRouting: [String: KoRegroupObjcRoute]
    private let owningClassName: String?
    private let sameClassMethodNames: Set<String>

    init(
        sourceFile: KoSourceFile,
        objcRouting: [String: KoRegroupObjcRoute],
        owningClassName: String? = nil,
        sameClassMethodNames: Set<String> = []
    ) {
        self.objcRouting = objcRouting
        self.owningClassName = owningClassName
        self.sameClassMethodNames = sameClassMethodNames
        super.init(sourceFile: sourceFile)
    }

    override func visit(_ node: MacroExpansionExprSyntax) -> ExprSyntax {
        if let rewritten = rewriteSelectorMacro(node) {
            return ExprSyntax(rewritten)
        }
        return super.visit(node)
    }

    override func visit(_ node: FunctionCallExprSyntax) -> ExprSyntax {
        if let rewritten = rewriteTargetActionCall(node) {
            return ExprSyntax(rewritten)
        }
        return super.visit(node)
    }

    // MARK: - Selector

    private func rewriteSelectorMacro(_ node: MacroExpansionExprSyntax) -> MacroExpansionExprSyntax? {
        guard node.macroName.text == "selector",
              let expression = node.arguments.first?.expression,
              let methodName = KoRegroupObjcSelectorExpr.methodName(in: expression),
              let route = objcRouting[methodName]
        else {
            return nil
        }

        let newExpr: ExprSyntax
        if shouldRewriteSameClassInbound(methodName: methodName, route: route) {
            guard let expr = KoRegroupObjcSelectorExpr.make(typeName: nil, methodName: methodName) else { return nil }
            newExpr = expr
        } else {
            guard let expr = KoRegroupObjcSelectorExpr.make(typeName: route.selectorType, methodName: methodName) else {
                return nil
            }
            newExpr = expr
        }

        var args = Array(node.arguments)
        guard !args.isEmpty else { return nil }
        args[0] = args[0].with(\.expression, newExpr)
        return node.with(\.arguments, LabeledExprListSyntax(args))
    }

    // MARK: - addTarget / addObserver

    private func rewriteTargetActionCall(_ node: FunctionCallExprSyntax) -> FunctionCallExprSyntax? {
        guard let callName = calleeName(node.calledExpression) else { return nil }
        var items = Array(node.arguments)
        guard !items.isEmpty else { return nil }

        switch callName {
        case "addTarget":
            guard let methodName = selectorMethodName(in: items, actionLabel: "action") else { return nil }
            guard let route = objcRouting[methodName] else { return nil }
            if shouldRewriteSameClassInbound(methodName: methodName, route: route) {
                guard let selfExpr = KoRegroupExprParser.parse("self") else { return nil }
                items[0] = items[0].with(\.expression, selfExpr)
                if let idx = items.firstIndex(where: { $0.label?.text == "action" }),
                   let sel = KoRegroupObjcSelectorExpr.make(typeName: nil, methodName: methodName)
                {
                    items[idx] = items[idx].with(\.expression, sel)
                }
            } else {
                if let target = KoRegroupExprParser.parse(route.targetAccessPath) {
                    items[0] = rewriteTargetExpression(items[0], route: route, replacement: target)
                }
                if let idx = items.firstIndex(where: { $0.label?.text == "action" }),
                   let sel = KoRegroupObjcSelectorExpr.make(typeName: route.selectorType, methodName: methodName)
                {
                    items[idx] = items[idx].with(\.expression, sel)
                }
            }
            return node.with(\.arguments, LabeledExprListSyntax(items))

        case "addObserver":
            guard let methodName = selectorMethodName(in: items, actionLabel: "selector") else { return nil }
            guard let route = objcRouting[methodName] else { return nil }
            if shouldRewriteSameClassInbound(methodName: methodName, route: route) {
                guard let selfExpr = KoRegroupExprParser.parse("self") else { return nil }
                items[0] = items[0].with(\.expression, selfExpr)
                if let idx = items.firstIndex(where: { $0.label?.text == "selector" }),
                   let sel = KoRegroupObjcSelectorExpr.make(typeName: nil, methodName: methodName)
                {
                    items[idx] = items[idx].with(\.expression, sel)
                }
            } else {
                if let target = KoRegroupExprParser.parse(route.targetAccessPath) {
                    items[0] = rewriteTargetExpression(items[0], route: route, replacement: target)
                }
                if let idx = items.firstIndex(where: { $0.label?.text == "selector" }),
                   let sel = KoRegroupObjcSelectorExpr.make(typeName: route.selectorType, methodName: methodName)
                {
                    items[idx] = items[idx].with(\.expression, sel)
                }
            }
            return node.with(\.arguments, LabeledExprListSyntax(items))

        default:
            if let rewritten = rewriteLabeledTargetActionCall(node, items: items) {
                return rewritten
            }
            return nil
        }
    }

    /// `someCfg(target: KoKernel.ko_shared, action: #selector(...))` 等带 label 的形态。
    private func rewriteLabeledTargetActionCall(
        _ node: FunctionCallExprSyntax,
        items: [LabeledExprSyntax]
    ) -> FunctionCallExprSyntax? {
        guard let targetIndex = items.firstIndex(where: { $0.label?.text == "target" }),
              let actionIndex = items.firstIndex(where: { $0.label?.text == "action" })
        else { return nil }
        guard let methodName = KoRegroupObjcSelectorExpr.methodName(in: items[actionIndex].expression),
              let route = objcRouting[methodName]
        else { return nil }

        var updated = items
        if shouldRewriteSameClassInbound(methodName: methodName, route: route) {
            if let selfExpr = KoRegroupExprParser.parse("self") {
                updated[targetIndex] = updated[targetIndex].with(\.expression, selfExpr)
            }
            if let sel = KoRegroupObjcSelectorExpr.make(typeName: nil, methodName: methodName) {
                updated[actionIndex] = updated[actionIndex].with(\.expression, sel)
            }
        } else {
            if let targetExpr = KoRegroupExprParser.parse(route.targetAccessPath) {
                updated[targetIndex] = rewriteTargetExpression(updated[targetIndex], route: route, replacement: targetExpr)
            }
            if let sel = KoRegroupObjcSelectorExpr.make(typeName: route.selectorType, methodName: methodName) {
                updated[actionIndex] = updated[actionIndex].with(\.expression, sel)
            }
        }
        return node.with(\.arguments, LabeledExprListSyntax(updated))
    }

    private func rewriteTargetExpression(
        _ arg: LabeledExprSyntax,
        route: KoRegroupObjcRoute,
        replacement: ExprSyntax
    ) -> LabeledExprSyntax {
        let text = arg.expression.trimmedDescription
        if text == "KoKernel.ko_shared" || text == "self" {
            return arg.with(\.expression, replacement)
        }
        if text == route.targetAccessPath { return arg }
        return arg.with(\.expression, replacement)
    }

    private func selectorMethodName(in args: [LabeledExprSyntax], actionLabel: String) -> String? {
        guard let arg = args.first(where: { $0.label?.text == actionLabel }) else { return nil }
        return KoRegroupObjcSelectorExpr.methodName(in: arg.expression)
    }

    private func calleeName(_ expr: ExprSyntax) -> String? {
        if let ref = expr.as(DeclReferenceExprSyntax.self) {
            return ref.baseName.text
        }
        if let member = expr.as(MemberAccessExprSyntax.self) {
            return member.declName.baseName.text
        }
        return nil
    }

    private func shouldRewriteSameClassInbound(methodName: String, route: KoRegroupObjcRoute) -> Bool {
        guard let owningClassName, route.className == owningClassName else { return false }
        return sameClassMethodNames.contains(methodName)
    }
}

// MARK: - Selector expression helpers

enum KoRegroupObjcSelectorExpr {
    static func methodName(in expression: ExprSyntax) -> String? {
        if let member = expression.as(MemberAccessExprSyntax.self) {
            return member.declName.baseName.text
        }
        if let ref = expression.as(DeclReferenceExprSyntax.self) {
            return ref.baseName.text
        }
        return nil
    }

    static func make(typeName: String?, methodName: String) -> ExprSyntax? {
        if let typeName, !typeName.isEmpty {
            return KoRegroupExprParser.parse("\(typeName).\(methodName)")
        }
        return ExprSyntax(DeclReferenceExprSyntax(baseName: .identifier(methodName)))
    }
}

/// 文件级 / 方法体级统一入口。
enum KoRegroupObjcSyntaxRewriter {
    static func rewrite(source: String, plan: KoRegroupPlan, owningClassName: String? = nil, sameClassMethodNames: Set<String> = []) -> String {
        guard !plan.objcMethodRouting.isEmpty else { return source }
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoRegroupObjc.swift"),
            relativePath: "KoRegroupObjc.swift",
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = KoRegroupObjcTargetRewriter(
            sourceFile: file,
            objcRouting: plan.objcMethodRouting,
            owningClassName: owningClassName,
            sameClassMethodNames: sameClassMethodNames
        )
        return KoRegroupSyntaxEmitter.emitSourceFile(rewriter.visit(tree))
    }
}
