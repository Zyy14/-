import Foundation
import SwiftParser
import SwiftSyntax

/// 生成代码校验、幂等检测、标识符消毒。
enum KoControlFlowSafety {
    static let markerSubstrings = ["_cf_", "_ko_cf_", "_KoCF", "enum _KoCF"]

    static func isTransformedSource(_ source: String) -> Bool {
        if markerSubstrings.contains(where: source.contains) { return true }
        if source.contains("enum _KoCF") { return true }
        return false
    }

    static func isTransformedItem(_ item: CodeBlockItemSyntax) -> Bool {
        isTransformedSource(item.trimmedDescription)
    }

    static func isTransformedIf(_ node: IfExprSyntax) -> Bool {
        if isTransformedSource(node.trimmedDescription) { return true }
        return isFlagSetterIf(node)
    }

    /// 跳过改写产物里的 `if cond { _ko_cf_x = "..." }` 赋值器。
    static func isFlagSetterIf(_ node: IfExprSyntax) -> Bool {
        KoControlFlowSyntaxAnalysis.isFlagSetterIf(node)
    }

    static func isTransformedGuard(_ node: GuardStmtSyntax) -> Bool {
        isTransformedSource(node.trimmedDescription)
    }

    static func isTransformedSwitch(_ node: SwitchExprSyntax) -> Bool {
        isTransformedSource(node.trimmedDescription)
    }

    /// 将生成片段包进函数体后必须能成功 parse。
    static func validatesAsBlock(_ source: String) -> Bool {
        guard !source.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return false }
        if source.range(of: #"\bguard\s+else\b"#, options: .regularExpression) != nil { return false }
        return KoControlFlowSyntaxBuilder.parseBlock(source) != nil
    }

    static func validatesAsFile(_ source: String) -> Bool {
        let tree = Parser.parse(source: source)
        return tree.hasError == false
    }

    static func sanitizeEnumCaseName(_ raw: String) -> String {
        var name = raw
            .replacingOccurrences(of: "-", with: "_")
            .replacingOccurrences(of: ".", with: "_")
        name = name.filter { $0.isLetter || $0.isNumber || $0 == "_" }
        if name.isEmpty { return "run" }
        if name.first?.isNumber == true { name = "c\(name)" }
        if name == "idle" || name == "default" || name == "self" { name = "c\(name)" }
        return name
    }

    static func sentinelIsValid(_ sentinel: String) -> Bool {
        !sentinel.isEmpty && !sentinel.contains("\"") && !sentinel.contains("\n")
    }

    static func flagNameIsValid(_ name: String) -> Bool {
        (name.hasPrefix("_cf_") || name.hasPrefix("_ko_cf_")) && name.count > 4
    }
}
