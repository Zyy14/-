import Foundation
import SwiftSyntax

/// 调用点绑定：读取同函数内 `let t = (label: expr, …)` 的成员初始化表达式（规划期结构，非类型推测）。
enum KoTupleMemberForwardTable {
    /// `"bundle.surface"` → 对应初始化表达式 `host`。
    static func forwardMap(before call: FunctionCallExprSyntax) -> [String: ExprSyntax] {
        var map: [String: ExprSyntax] = [:]
        var current: Syntax? = Syntax(call)
        while let parent = current?.parent {
            if let fn = parent.as(FunctionDeclSyntax.self) {
                if let body = fn.body {
                    collect(from: body, before: call, into: &map)
                }
                break
            }
            current = parent
        }
        return map
    }

    /// 绑定解析用表达式：`bundle.surface` → `host`；输出实参仍保留原 AST。
    static func bindingExpression(for expr: ExprSyntax, forwards: [String: ExprSyntax]) -> ExprSyntax {
        let core = KoParamCallArgumentBuilder.unwrapForPositionalBinding(expr)
        guard let member = core.as(MemberAccessExprSyntax.self),
              let base = member.base?.as(DeclReferenceExprSyntax.self)?.baseName.text
        else { return expr }
        let key = memberKey(tuple: base, label: member.declName.baseName.text)
        if let forwarded = forwards[key] {
            return forwarded
        }
        return expr
    }

    static func hasTupleForward(for expr: ExprSyntax, forwards: [String: ExprSyntax]) -> Bool {
        let core = KoParamCallArgumentBuilder.unwrapForPositionalBinding(expr)
        guard let member = core.as(MemberAccessExprSyntax.self),
              let base = member.base?.as(DeclReferenceExprSyntax.self)?.baseName.text
        else { return false }
        return forwards[memberKey(tuple: base, label: member.declName.baseName.text)] != nil
    }

    static func memberKey(tuple: String, label: String) -> String {
        "\(tuple).\(label)"
    }

    // MARK: - Catalog (directory scan at plan / regroup time)

    /// `relativePath|functionName` → memberKey → init expr source text。
    static func buildIndex(fromDirectory directory: URL) -> [String: [String: String]] {
        guard let urls = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        ).filter({ $0.pathExtension == "swift" }) else {
            return [:]
        }
        var index: [String: [String: String]] = [:]
        for url in urls {
            let text = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            let file = KoSourceFile(url: url, relativePath: url.lastPathComponent, text: text)
            let tree = KoSyntaxParser.parse(file: file)
            mergeFunctionIndexes(from: tree, fileName: file.relativePath, into: &index)
        }
        return index
    }

    static func forwardMap(
        for call: FunctionCallExprSyntax,
        fileName: String,
        catalogIndex: [String: [String: String]]
    ) -> [String: ExprSyntax] {
        let live = forwardMap(before: call)
        guard live.isEmpty,
              let fn = enclosingFunctionName(containing: Syntax(call)),
              let stored = catalogIndex["\(fileName)|\(fn)"]
        else {
            return live
        }
        var map: [String: ExprSyntax] = [:]
        for (key, text) in stored {
            map[key] = KoParamSyntaxFactory.parseExpr(text)
        }
        return map
    }

    private static func enclosingFunctionName(containing node: Syntax) -> String? {
        var current: Syntax? = node
        while let parent = current?.parent {
            if let fn = parent.as(FunctionDeclSyntax.self) {
                return fn.name.text
            }
            current = parent
        }
        return nil
    }

    private static func mergeFunctionIndexes(
        from tree: SourceFileSyntax,
        fileName: String,
        into index: inout [String: [String: String]]
    ) {
        for item in tree.statements {
            guard let fn = item.item.as(FunctionDeclSyntax.self),
                  let body = fn.body
            else { continue }
            var map: [String: ExprSyntax] = [:]
            collectAllTupleLiterals(in: body, into: &map)
            guard !map.isEmpty else { continue }
            let key = "\(fileName)|\(fn.name.text)"
            index[key] = map.mapValues { $0.description.trimmingCharacters(in: .whitespacesAndNewlines) }
        }
    }

    private static func collect(
        from block: CodeBlockSyntax,
        before call: FunctionCallExprSyntax,
        into map: inout [String: ExprSyntax]
    ) {
        for stmt in block.statements {
            if statementContains(stmt, node: Syntax(call)) { break }
            collectTupleLiterals(in: stmt, into: &map)
        }
    }

    private static func collectAllTupleLiterals(
        in block: CodeBlockSyntax,
        into map: inout [String: ExprSyntax]
    ) {
        for stmt in block.statements {
            collectTupleLiterals(in: stmt, into: &map)
        }
    }

    private static func collectTupleLiterals(
        in stmt: CodeBlockItemSyntax,
        into map: inout [String: ExprSyntax]
    ) {
        guard let varDecl = stmt.item.as(VariableDeclSyntax.self) else { return }
        for binding in varDecl.bindings {
            guard let pattern = binding.pattern.as(IdentifierPatternSyntax.self),
                  let initValue = binding.initializer?.value
            else { continue }
            guard let tuple = KoParamCallArgumentBuilder
                .unwrapForPositionalBinding(ExprSyntax(initValue))
                .as(TupleExprSyntax.self)
            else { continue }
            let tupleName = pattern.identifier.text
            for element in tuple.elements {
                guard let label = element.label?.text else { continue }
                map[memberKey(tuple: tupleName, label: label)] = ExprSyntax(element.expression)
            }
        }
    }

    private static func statementContains(_ stmt: CodeBlockItemSyntax, node: Syntax) -> Bool {
        let nodePos = node.positionAfterSkippingLeadingTrivia
        let stmtStart = stmt.positionAfterSkippingLeadingTrivia
        let stmtEnd = stmt.endPosition
        return stmtStart <= nodePos && nodePos < stmtEnd
    }
}
