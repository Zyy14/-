import Foundation
import SwiftParser
import SwiftSyntax

/// 方法改为 `static` 后：去掉 closure 里原有的 `if let x = self` / `guard let self`（实例 + `[weak self]` 时合法，static 下 `self` 为 metatype）。
enum KoRegroupStaticSelfBindingRepair {
    static func repair(source: String, relativePath: String) -> String {
        let file = KoSourceFile(
            url: URL(fileURLWithPath: relativePath),
            relativePath: relativePath,
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        let rewriter = StaticFunctionBodyRewriter(sourceFile: file)
        let rewritten = rewriter.visit(tree)
        guard let sourceFile = rewritten.as(SourceFileSyntax.self) else { return source }
        return sourceFile.description
    }

    private final class StaticFunctionBodyRewriter: KoSyntaxRewriterBase {
        override func visit(_ node: FunctionDeclSyntax) -> DeclSyntax {
            guard node.modifiers.contains(where: { $0.name.text == "static" }),
                  let body = node.body
            else {
                return super.visit(node)
            }
            let bodyText = KoRegroupSyntaxEmitter.emitCodeBlockBody(body)
            let repaired = KoRegroupBodyCaptureRewriter.repairStaticMethodBody(
                bodyText,
                relativePath: sourceFile.relativePath
            )
            guard repaired != bodyText else {
                return super.visit(node)
            }
            let wrapped = "func _ko_static_body() {\n\(repaired)\n}"
            let wrapFile = KoSourceFile(
                url: URL(fileURLWithPath: sourceFile.relativePath),
                relativePath: sourceFile.relativePath,
                text: wrapped
            )
            let reparsed = KoSyntaxParser.parse(file: wrapFile)
            guard let funcDecl = reparsed.statements.first?.item.as(FunctionDeclSyntax.self),
                  let parsedBody = funcDecl.body
            else {
                return super.visit(node)
            }
            return DeclSyntax(node.with(\.body, parsedBody))
        }
    }
}

extension KoRegroupBodyCaptureRewriter {
    static func repairStaticMethodBody(_ body: String, relativePath: String) -> String {
        let trimmed = body.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return trimmed }
        let wrapped = "func _ko_static_body() {\n\(trimmed)\n}"
        let file = KoSourceFile(
            url: URL(fileURLWithPath: relativePath),
            relativePath: relativePath,
            text: wrapped
        )
        let classPlan = staticCaptureClassPlan(fileName: relativePath)
        var tree = KoSyntaxParser.parse(file: file)
        tree = KoRegroupBodyCaptureRewriter(sourceFile: file, classPlan: classPlan).visit(tree)
        guard let funcDecl = tree.statements.first?.item.as(FunctionDeclSyntax.self),
              let code = funcDecl.body
        else {
            return trimmed
        }
        return KoRegroupSyntaxEmitter.emitCodeBlockBody(code)
    }

    static func staticCaptureClassPlan(fileName: String) -> KoRegroupClassPlan {
        KoRegroupClassPlan(
            index: 0,
            className: "_",
            fileName: fileName,
            typeKind: .class,
            form: .staticMethods,
            koSingletonName: "",
            koKernelPropertyName: "",
            initParamName: "",
            koKernelHolderName: nil,
            hostContainer: nil,
            visibility: nil,
            superclass: nil,
            protocols: [],
            holderProtocolName: nil,
            methods: [],
            imports: []
        )
    }
}
