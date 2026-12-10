import Foundation
import SwiftSyntax

/// 变换后源码门禁：检测已知错误模式（nil 删键、CCCrypt 魔数、`_` 实参等）。
enum KoTransformValidator {
    struct Issue: Equatable, CustomStringConvertible {
        let file: String
        let line: Int
        let rule: String
        let message: String

        var description: String {
            "\(file):\(line) [\(rule)] \(message)"
        }
    }

    static let placeholderStringLiterals: Set<String> = ["F1", "2D", "F2", "2F"]

    static func validate(files: [KoSourceFile]) -> [Issue] {
        var all: [Issue] = []
        for file in files {
            all.append(contentsOf: phantomKernelHolderIssues(in: file))
            let tree = KoSyntaxParser.parse(file: file)
            let converter = SourceLocationConverter(fileName: file.relativePath, tree: tree)
            let visitor = Visitor(file: file, converter: converter)
            visitor.walk(tree)
            all.append(contentsOf: visitor.issues)
        }
        return all.sorted {
            if $0.file != $1.file { return $0.file < $1.file }
            if $0.line != $1.line { return $0.line < $1.line }
            return $0.rule < $1.rule
        }
    }

    private static func phantomKernelHolderIssues(in file: KoSourceFile) -> [Issue] {
        var issues: [Issue] = []
        let lines = file.text.components(separatedBy: "\n")
        for (index, line) in lines.enumerated() {
            guard line.contains(".ko_holder") else { continue }
            issues.append(
                Issue(
                    file: file.relativePath,
                    line: index + 1,
                    rule: "phantom_kernel_holder",
                    message: "`.ko_holder` is not a KoKernel property; regroup routing used a bad fallback"
                )
            )
        }
        return issues
    }

    private final class Visitor: SyntaxVisitor {
        let file: KoSourceFile
        let converter: SourceLocationConverter
        var issues: [Issue] = []

        init(file: KoSourceFile, converter: SourceLocationConverter) {
            self.file = file
            self.converter = converter
            super.init(viewMode: .sourceAccurate)
        }

        override func visit(_ node: FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
            guard let methodName = KoParamCallMatcher.methodName(from: node.calledExpression) else {
                return .visitChildren
            }

            if methodName == "ko_set" || methodName == "ko_setHost" {
                checkNilStorageArguments(node, methodName: methodName)
            }

            if methodName == "CCCrypt" {
                checkCCCryptOperation(node)
            }

            if methodName.hasPrefix("ko_") {
                checkWildcardArguments(node, methodName: methodName)
                checkPlaceholderLiterals(node, methodName: methodName)
            }

            return .visitChildren
        }

        private func checkNilStorageArguments(_ node: FunctionCallExprSyntax, methodName: String) {
            for (index, arg) in node.arguments.enumerated() {
                guard arg.expression.as(NilLiteralExprSyntax.self) != nil else { continue }
                guard isStorageValueArgument(methodName: methodName, argumentIndex: index) else { continue }
                if allowsIntentionalStorageClear(node: node, methodName: methodName) { continue }
                let label = arg.label?.text ?? "_"
                record(
                    node: arg,
                    rule: "nil_storage_placeholder",
                    message: "\(methodName) must not pass nil for '\(label)' (deletes key; use real value or explicit teardown key)"
                )
            }
        }

        private func isStorageValueArgument(methodName: String, argumentIndex: Int) -> Bool {
            switch methodName {
            case "ko_set": return argumentIndex == 1
            case "ko_setHost": return argumentIndex == 2
            default: return false
            }
        }

        /// 手写 teardown：`ko_set("loginVc", nil)` 等语义化键名清除。
        private func allowsIntentionalStorageClear(
            node: FunctionCallExprSyntax,
            methodName: String
        ) -> Bool {
            let keyIndex = methodName == "ko_setHost" ? 1 : 0
            let args = Array(node.arguments)
            guard args.count > keyIndex else { return false }
            let keyArg = args[keyIndex]
            guard let lit = keyArg.expression.as(StringLiteralExprSyntax.self) else { return false }
            let key = lit.segments.description
                .replacingOccurrences(of: "\"", with: "")
                .trimmingCharacters(in: CharacterSet.whitespaces)
            guard key.count >= 3 else { return false }
            return key.allSatisfy { $0.isLetter || $0.isNumber || $0 == "_" }
        }

        private func checkCCCryptOperation(_ node: FunctionCallExprSyntax) {
            for arg in node.arguments {
                let label = arg.label?.text ?? ""
                guard label == "op" || label.isEmpty else { continue }
                if let intLit = arg.expression.as(IntegerLiteralExprSyntax.self),
                   intLit.literal.text == "3"
                {
                    record(
                        node: arg,
                        rule: "cccrypt_op_literal",
                        message: "CCCrypt op must use kCCEncrypt/kCCDecrypt, not literal 3"
                    )
                    return
                }
                if let intLit = arg.expression.as(IntegerLiteralExprSyntax.self),
                   intLit.literal.text == "0"
                {
                    continue
                }
            }
        }

        private func checkWildcardArguments(_ node: FunctionCallExprSyntax, methodName: String) {
            for arg in node.arguments {
                if let ref = arg.expression.as(DeclReferenceExprSyntax.self),
                   ref.baseName.text == "_"
                {
                    record(
                        node: arg,
                        rule: "wildcard_argument",
                        message: "\(methodName) call uses '_' as argument expression"
                    )
                }
            }
        }

        private func checkPlaceholderLiterals(_ node: FunctionCallExprSyntax, methodName: String) {
            for arg in node.arguments {
                guard let lit = arg.expression.as(StringLiteralExprSyntax.self) else { continue }
                let text = lit.segments.description
                    .replacingOccurrences(of: "\"", with: "")
                    .trimmingCharacters(in: .whitespaces)
                guard KoTransformValidator.placeholderStringLiterals.contains(text) else { continue }
                record(
                    node: arg,
                    rule: "placeholder_string_literal",
                    message: "\(methodName) uses placeholder string \"\(text)\""
                )
            }
        }

        private func record(node: some SyntaxProtocol, rule: String, message: String) {
            let loc = node.startLocation(converter: converter)
            issues.append(
                Issue(
                    file: file.relativePath,
                    line: loc.line,
                    rule: rule,
                    message: message
                )
            )
        }
    }
}
