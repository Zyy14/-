import Foundation
import SwiftSyntax

/// 搬迁方法体单次 parse 的 AST 流水线（P0：kernel 存储 / 调用路由 / delegate / host 成员 / capture）。
enum KoRegroupBodySyntaxPipeline {
    static func rewrite(body: String, context: KoRegroupBodyCallContext) -> String {
        let trimmed = body.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return trimmed }
        let wrapped = wrapBody(trimmed, context: context)
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "KoRegroupBody.swift"),
            relativePath: "KoRegroupBody.swift",
            text: wrapped
        )
        var tree = KoSyntaxParser.parse(file: file)

        tree = KoRegroupKernelStorageRewriter(sourceFile: file, classPlan: context.classPlan).visit(tree)

        let callRewriter = KoRegroupCallRewriter(
            sourceFile: file,
            routing: context.routing,
            bodyContext: context
        )
        tree = callRewriter.visit(tree)

        let delegateMap = KoRegroupDelegateAccess.map(plan: context.regroupPlan)
        tree = KoRegroupBodyDelegateRewriter(
            sourceFile: file,
            delegateByProtocol: delegateMap,
            methodRouting: context.routing,
            callSiteCatalog: context.callSiteCatalog
        ).visit(tree)

        tree = KoRegroupBodyHostMemberRewriter(sourceFile: file, classPlan: context.classPlan).visit(tree)

        if context.classPlan.form == .staticMethods
            || (context.classPlan.typeKind != .class && context.classPlan.form != .staticMethods)
        {
            tree = KoRegroupBodyCaptureRewriter(
                sourceFile: file,
                classPlan: context.classPlan,
                regroupPlan: context.regroupPlan
            ).visit(tree)
        }

        if !context.regroupPlan.objcMethodRouting.isEmpty {
            let objcRewriter = KoRegroupObjcTargetRewriter(
                sourceFile: file,
                objcRouting: context.regroupPlan.objcMethodRouting,
                owningClassName: context.classPlan.className,
                sameClassMethodNames: Set(context.classPlan.methods.map(\.method.name))
            )
            tree = objcRewriter.visit(tree)
        }

        guard let funcDecl = tree.statements.first?.item.as(FunctionDeclSyntax.self),
              let code = funcDecl.body
        else {
            return KoRegroupKoSetClosureTyping.apply(to: trimmed, keyTypes: context.koSetKeyTypes)
        }
        let emitted = KoRegroupSyntaxEmitter.emitCodeBlockBody(code)
        return KoRegroupKoSetClosureTyping.apply(to: emitted, keyTypes: context.koSetKeyTypes)
    }

    /// 注入原方法形参，使 `var pending = request` 等拷贝能解析出 `SKProductsRequest` 等 receiver 类型。
    private static func wrapBody(_ body: String, context: KoRegroupBodyCallContext) -> String {
        guard let methodPlan = context.classPlan.methods.first(where: { $0.method.name == context.currentMethodName })
        else {
            return "func _ko_regroup_body() {\n\(body)\n}"
        }
        let params = methodPlan.method.params.filter { !$0.isClosure }
        guard !params.isEmpty else {
            return "func _ko_regroup_body() {\n\(body)\n}"
        }
        let paramText = params.map { spec in
            if spec.label == "_" {
                return "_ \(spec.name): \(spec.typeText)"
            }
            if spec.label == spec.name {
                return "\(spec.name): \(spec.typeText)"
            }
            return "\(spec.label) \(spec.name): \(spec.typeText)"
        }.joined(separator: ", ")
        return "func _ko_regroup_body(\(paramText)) {\n\(body)\n}"
    }
}
