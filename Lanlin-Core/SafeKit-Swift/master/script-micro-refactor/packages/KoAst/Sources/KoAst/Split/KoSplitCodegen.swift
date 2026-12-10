import Foundation
import SwiftParser
import SwiftSyntax

enum KoSplitCodegen {
    static func parseParameterNames(_ signature: String) -> [String] {
        parseParameters(signature).map(\.name)
    }

    static func hasInoutParams(_ signature: String) -> Bool {
        parseParameters(signature).contains(where: \.isInout)
    }

    static func replacement(
        for plan: KoSplitPlan,
        indent: String,
        downstreamText: String = "",
        parentReturnType: String = "Void"
    ) -> (callLines: [String], helperDecl: String?) {
        switch plan.style {
        case .method:
            return methodReplacement(
                plan: plan,
                indent: indent,
                downstreamText: downstreamText,
                parentReturnType: parentReturnType
            )
        case .closure:
            return closureReplacement(
                plan: plan,
                indent: indent,
                downstreamText: downstreamText,
                parentReturnType: parentReturnType
            )
        }
    }

    private static func methodReplacement(
        plan: KoSplitPlan,
        indent: String,
        downstreamText: String,
        parentReturnType: String
    ) -> (callLines: [String], helperDecl: String?) {
        let block = plan.block
        let params = helperParameters(from: parseParameters(block.inSignature), body: block.bodyText)
        let callArgs = callArguments(params)

        let out = block.outSignature.trimmingCharacters(in: .whitespaces)
        var bodyLinesForBinding = block.bodyText
            .components(separatedBy: "\n")
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty }
        let binding = assignmentBinding(
            for: out,
            resultBind: block.resultBind,
            fallback: "splitResult",
            bodyLines: bodyLinesForBinding
        )
        var callLines: [String] = []
        if out == "Void" {
            callLines.append("\(indent)\(block.helperName)(\(callArgs))")
        } else if block.hasTopLevelReturn, !out.hasSuffix("?") {
            callLines.append("\(indent)return \(block.helperName)(\(callArgs))")
        } else if out.hasSuffix("?") {
            if parentFunctionReturnsVoid(parentReturnType),
               binding.hasPrefix("("), binding.contains(",") {
                callLines.append(
                    "\(indent)guard let \(binding) = \(block.helperName)(\(callArgs)) else { return }"
                )
            } else if parentFunctionReturnsVoid(parentReturnType) {
                let kw = bindingKeyword(
                    binding: binding,
                    body: block.bodyText,
                    downstream: downstreamText
                )
                callLines.append("\(indent)\(kw) \(binding) = \(block.helperName)(\(callArgs))")
            } else {
                let kw = bindingKeyword(
                    binding: binding,
                    body: block.bodyText,
                    downstream: downstreamText
                )
                let fail = guardFailureReturn(parentReturnType: parentReturnType)
                callLines.append("\(indent)guard \(kw) \(binding) = \(block.helperName)(\(callArgs)) else { \(fail) }")
            }
        } else if binding.hasPrefix("("), binding.contains(",") {
            let kw = bindingKeyword(
                binding: binding,
                body: block.bodyText,
                downstream: downstreamText
            )
            callLines.append("\(indent)\(kw) \(binding) = \(block.helperName)(\(callArgs))")
        } else {
            let kw = bindingKeyword(
                binding: binding,
                body: block.bodyText,
                downstream: downstreamText
            )
            callLines.append("\(indent)\(kw) \(binding) = \(block.helperName)(\(callArgs))")
        }

        let paramList = params.map(parameterDeclaration).joined(separator: ", ")

        let returnType = out == "Void" ? "" : " -> \(out)"
        let bodyIndent = indent + "    "
        var bodyLines = block.bodyText
            .components(separatedBy: "\n")
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty }
        bodyLines = normalizeBodyForOptionalReturn(bodyLines, out: out)
        if out != "Void", !bodyEndsWithReturn(bodyLines) {
            if let ret = tupleReturnStatement(for: out, resultBind: block.resultBind, bodyLines: bodyLines) {
                bodyLines.append(ret)
            } else if let ret = explicitReturnStatement(resultBind: block.resultBind, bodyLines: bodyLines) {
                bodyLines.append(ret)
            }
        }
        let indentedBody = bodyLines.map { bodyIndent + $0 }.joined(separator: "\n")

        let helper = """
        \(indent)func \(block.helperName)(\(paramList))\(returnType) {
        \(indentedBody)
        \(indent)}
        """
        return (callLines, helper)
    }

    /// `out: T?` 且块内 `guard … else { return }` → `return nil`（method / closure 共用）
    private static func normalizeBodyForOptionalReturn(_ lines: [String], out: String) -> [String] {
        guard out.trimmingCharacters(in: .whitespaces).hasSuffix("?") else { return lines }
        return lines.map { line in
            line
                .replacingOccurrences(of: "else { return }", with: "else { return nil }")
                .replacingOccurrences(of: "else {return}", with: "else { return nil }")
        }
    }

    private static func parentFunctionReturnsVoid(_ parentReturnType: String) -> Bool {
        let t = parentReturnType.trimmingCharacters(in: .whitespaces)
        return t.isEmpty || t == "Void" || t == "()"
    }

    private static func guardFailureReturn(parentReturnType: String) -> String {
        let t = parentReturnType.trimmingCharacters(in: .whitespaces)
        if parentFunctionReturnsVoid(t) { return "return" }
        if t.hasSuffix("?") { return "return nil" }
        return "return"
    }

    private static func closureReplacement(
        plan: KoSplitPlan,
        indent: String,
        downstreamText: String,
        parentReturnType: String
    ) -> (callLines: [String], helperDecl: String?) {
        let block = plan.block
        let realParams = parseParameters(block.inSignature)
        var closureParams = realParams
        if let extra = plan.extraClosureParam {
            closureParams.append(
                ParsedParam(
                    label: "_",
                    name: extra.name,
                    typeText: extra.typeText,
                    isInout: false
                )
            )
        }

        let localName = closureLocalName(helperName: block.helperName)
        let paramDecls = closureParams.map(parameterDeclaration).joined(separator: ", ")
        let callArgs = closureCallArguments(realParams: realParams, extra: plan.extraClosureParam)

        let out = block.outSignature.trimmingCharacters(in: .whitespaces)
        let returnClause = out == "Void" ? "" : " -> \(out)"

        let bodyIndent = indent + "    "
        var bodyLines = block.bodyText.components(separatedBy: "\n").map {
            $0.trimmingCharacters(in: .whitespaces)
        }.filter { !$0.isEmpty }

        if let extra = plan.extraClosureParam, !extra.useStatements.isEmpty {
            let safeIndices = Self.safeInsertIndices(for: bodyLines)
            let preferred = min(max(extra.useStatementInsertIndex, 0), bodyLines.count)
            let insertAt = safeIndices.contains(preferred)
                ? preferred
                : safeIndices.min(by: { abs($0 - preferred) < abs($1 - preferred) }) ?? 0
            bodyLines.insert(contentsOf: extra.useStatements, at: insertAt)
        }
        bodyLines = normalizeBodyForOptionalReturn(bodyLines, out: out)
        if out != "Void", !bodyEndsWithReturn(bodyLines) {
            if let ret = tupleReturnStatement(for: out, resultBind: block.resultBind, bodyLines: bodyLines) {
                bodyLines.append(ret)
            } else if let ret = explicitReturnStatement(resultBind: block.resultBind, bodyLines: bodyLines) {
                bodyLines.append(ret)
            }
        }
        bodyLines = qualifyClosureBody(bodyLines, params: realParams)

        let closureBody = bodyLines.map { bodyIndent + $0 }.joined(separator: "\n")
        let closureDef = "\(indent)let \(localName) = { (\(paramDecls))\(returnClause) in\n\(closureBody)\n\(indent)}"

        if out == "Void" {
            return ([closureDef, "\(indent)\(localName)(\(callArgs))"], nil)
        }
        if block.hasTopLevelReturn, !out.hasSuffix("?") {
            return ([closureDef, "\(indent)return \(localName)(\(callArgs))"], nil)
        }

        let closureBodyLines = block.bodyText.components(separatedBy: "\n").map {
            $0.trimmingCharacters(in: .whitespaces)
        }.filter { !$0.isEmpty }
        let binding = assignmentBinding(
            for: out,
            resultBind: block.resultBind,
            fallback: "splitResult",
            bodyLines: closureBodyLines
        )
        let callLine: String
        if out.hasSuffix("?") {
            if parentFunctionReturnsVoid(parentReturnType),
               binding.hasPrefix("("), binding.contains(",") {
                callLine = "\(indent)guard let \(binding) = \(localName)(\(callArgs)) else { return }"
            } else if parentFunctionReturnsVoid(parentReturnType) {
                let kw = bindingKeyword(
                    binding: binding,
                    body: block.bodyText,
                    downstream: downstreamText
                )
                callLine = "\(indent)\(kw) \(binding) = \(localName)(\(callArgs))"
            } else {
                let kw = bindingKeyword(
                    binding: binding,
                    body: block.bodyText,
                    downstream: downstreamText
                )
                let fail = guardFailureReturn(parentReturnType: parentReturnType)
                callLine = "\(indent)guard \(kw) \(binding) = \(localName)(\(callArgs)) else { \(fail) }"
            }
        } else {
            let bindingKw = bindingKeyword(
                binding: binding,
                body: block.bodyText,
                downstream: downstreamText
            )
            callLine = "\(indent)\(bindingKw) \(binding) = \(localName)(\(callArgs))"
        }
        return ([closureDef, callLine], nil)
    }

    /// 标注名去掉 `ko_` 前缀，用作闭包局部变量名
    static func closureLocalName(helperName: String) -> String {
        if helperName.hasPrefix("ko_") {
            return String(helperName.dropFirst(3))
        }
        return helperName
    }

    /// 副作用语句可安全插入的行索引（顶层语句边界；跳过 guard/if 多行条件、字面量内部、顶层 return 之后）
    static func safeInsertIndices(for bodyLines: [String]) -> [Int] {
        guard !bodyLines.isEmpty else { return [0] }
        var indices: [Int] = [0]
        var depth = 0
        var inControlFlowCondition = false
        for (index, line) in bodyLines.enumerated() {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            if trimmed.isEmpty { continue }

            if inControlFlowCondition {
                if controlFlowConditionComplete(trimmed) {
                    inControlFlowCondition = false
                } else {
                    depth += bracketDepthDelta(trimmed)
                    if depth < 0 { depth = 0 }
                    continue
                }
            }

            if trimmed.hasPrefix("return ") || trimmed == "return" {
                if depth == 0 { break }
                depth += bracketDepthDelta(trimmed)
                continue
            }

            if startsControlFlowCondition(trimmed), !controlFlowConditionComplete(trimmed) {
                inControlFlowCondition = true
                depth += bracketDepthDelta(trimmed)
                if depth < 0 { depth = 0 }
                continue
            }

            depth += bracketDepthDelta(trimmed)
            if depth < 0 { depth = 0 }
            if depth == 0, !trimmed.hasSuffix(","), !inControlFlowCondition {
                indices.append(index + 1)
            }
        }
        return Array(Set(indices)).sorted()
    }

    /// `guard` / 无 `{` 的 `if`·`while`·`for` 多行条件起始
    private static func startsControlFlowCondition(_ line: String) -> Bool {
        if line.hasPrefix("guard ") { return true }
        if line.hasPrefix("if "), !line.contains("{") { return true }
        if line.hasPrefix("while "), !line.contains("{") { return true }
        if line.hasPrefix("for "), line.contains(","), !line.contains("{") { return true }
        return false
    }

    /// 控制流条件已结束（出现 `else` 或 `{` 体）
    private static func controlFlowConditionComplete(_ line: String) -> Bool {
        if line.contains(" else {") || line.contains(" else{") { return true }
        if line.hasPrefix("else ") || line == "else" || line.hasPrefix("else{") || line.hasPrefix("else {") {
            return true
        }
        if line.contains("{") { return true }
        return false
    }

    /// 统计一行中 `[](){}` 深度变化（忽略字符串字面量内的括号）
    private static func bracketDepthDelta(_ line: String) -> Int {
        var delta = 0
        var inString = false
        var escaped = false
        for char in line {
            if escaped {
                escaped = false
                continue
            }
            if inString {
                if char == "\\" { escaped = true }
                else if char == "\"" { inString = false }
                continue
            }
            if char == "\"" {
                inString = true
                continue
            }
            switch char {
            case "[", "(", "{": delta += 1
            case "]", ")", "}": delta -= 1
            default: break
            }
        }
        return delta
    }

    /// 块体内对参数 `name[...] =` 赋值时，helper 参数升级为 `inout`
    private static func helperParameters(from params: [ParsedParam], body: String) -> [ParsedParam] {
        params.map { p in
            guard !p.isInout, subscriptAssigns(to: p.name, in: body) else { return p }
            return ParsedParam(label: p.label, name: p.name, typeText: p.typeText, isInout: true)
        }
    }

    private static func parameterDeclaration(_ p: ParsedParam) -> String {
        if p.isInout {
            if p.label == "_" {
                return "_ \(p.name): inout \(p.typeText)"
            }
            return "\(p.label) \(p.name): inout \(p.typeText)"
        }
        if p.label == "_" {
            return "_ \(p.name): \(p.typeText)"
        }
        if p.label == p.name {
            return "\(p.name): \(p.typeText)"
        }
        return "\(p.label) \(p.name): \(p.typeText)"
    }

    private static func callArguments(_ params: [ParsedParam]) -> String {
        closureCallArguments(realParams: params, extra: nil)
    }

    /// 闭包调用：真实参数用变量名，额外参数只传字面量默认值（不用未定义的参数名）
    private static func closureCallArguments(
        realParams: [ParsedParam],
        extra: KoSplitExtraParam?
    ) -> String {
        var parts: [String] = []
        for p in realParams {
            let value = closureCallSiteValue(for: p)
            if p.label == "_" {
                parts.append(value)
            } else {
                parts.append("\(p.label): \(value)")
            }
        }
        if let extra = extra {
            parts.append(extra.defaultValue)
        }
        return parts.joined(separator: ", ")
    }

    private struct ParsedParam {
        let label: String
        let name: String
        let typeText: String
        let isInout: Bool
    }

    private static func parseParameters(_ signature: String) -> [ParsedParam] {
        KoSignatureParamParser.parseParameters(signature).map {
            ParsedParam(label: $0.label, name: $0.name, typeText: $0.typeText, isInout: $0.isInout)
        }
    }

    private static func assignmentBinding(for out: String, resultBind: String?, fallback: String, bodyLines: [String] = []) -> String {
        if let bind = resultBind?.trimmingCharacters(in: .whitespaces), !bind.isEmpty {
            return bind
        }
        if let inferred = inferPrimaryLetName(from: bodyLines) {
            return inferred
        }
        var trimmed = out.trimmingCharacters(in: .whitespaces)
        if trimmed.hasSuffix("?") {
            trimmed = String(trimmed.dropLast())
        }
        if trimmed.hasPrefix("("), trimmed.hasSuffix(")") {
            let inner = String(trimmed.dropFirst().dropLast())
            let parts = splitTopLevelComma(inner)
            let names = parts.map { piece -> String in
                let p = piece.trimmingCharacters(in: .whitespaces)
                if let colon = p.firstIndex(of: ":") {
                    return String(p[..<colon]).trimmingCharacters(in: .whitespaces)
                }
                return p
            }
            if names.count > 1 {
                return "(\(names.joined(separator: ", ")))"
            }
            if let first = names.first, !first.isEmpty {
                return first
            }
        }
        return fallback
    }

    private static func bodyDeclaresMutable(_ name: String, in body: String) -> Bool {
        let trimmed = name.trimmingCharacters(in: .whitespaces)
        guard !trimmed.isEmpty, !trimmed.hasPrefix("(") else { return false }
        return body.contains("var \(trimmed)")
    }

    private static func bindingKeyword(binding: String, body: String, downstream: String) -> String {
        let needsVar = binding.hasPrefix("(") && binding.contains(",")
            ? needsMutableTupleBinding(binding, in: body, downstream: downstream)
            : needsMutableBinding(binding, in: body, downstream: downstream)
        return needsVar ? "var" : "let"
    }

    /// 元组解构 `(a, b)`：任一元素需可变则整体用 `var`
    private static func needsMutableTupleBinding(_ binding: String, in body: String, downstream: String) -> Bool {
        for name in tupleBindingNames(binding) {
            if needsMutableBinding(name, in: body, downstream: downstream) {
                return true
            }
        }
        return false
    }

    private static func tupleBindingNames(_ binding: String) -> [String] {
        let trimmed = binding.trimmingCharacters(in: .whitespaces)
        guard trimmed.hasPrefix("("), trimmed.hasSuffix(")") else { return [] }
        let inner = String(trimmed.dropFirst().dropLast())
        return splitTopLevelComma(inner).map { piece -> String in
            let p = piece.trimmingCharacters(in: .whitespaces)
            if let colon = p.firstIndex(of: ":") {
                return String(p[..<colon]).trimmingCharacters(in: .whitespaces)
            }
            return p
        }.filter { !$0.isEmpty }
    }

    /// 同函数后续代码或块体内对 `name[...] =` / `&name` 时需 `var` 绑定
    private static func needsMutableBinding(_ name: String, in body: String, downstream: String) -> Bool {
        if bodyDeclaresMutable(name, in: body) { return true }
        let text = body + "\n" + downstream
        if text.range(of: "&\(name)", options: []) != nil {
            return true
        }
        return subscriptAssigns(to: name, in: text)
    }

    private static func subscriptAssigns(to name: String, in text: String) -> Bool {
        let trimmed = name.trimmingCharacters(in: .whitespaces)
        guard !trimmed.isEmpty, !trimmed.hasPrefix("(") else { return false }
        let pattern = #"\#(trimmed)\s*\[[^\]]+\]\s*="#
        return text.range(of: pattern, options: .regularExpression) != nil
    }

    /// 块内首个 `let name =`（如 `let alert = UIAlertController`）
    private static func inferPrimaryLetName(from bodyLines: [String]) -> String? {
        for line in bodyLines {
            let t = line.trimmingCharacters(in: .whitespaces)
            guard t.hasPrefix("let ") else { continue }
            guard let eq = t.range(of: " = ") else { continue }
            let name = String(t[t.index(t.startIndex, offsetBy: 4)..<eq.lowerBound])
                .trimmingCharacters(in: .whitespaces)
            if !name.isEmpty { return name }
        }
        return nil
    }

    private static func explicitReturnStatement(resultBind: String?, bodyLines: [String]) -> String? {
        var bind = resultBind?.trimmingCharacters(in: .whitespaces)
        if bind?.isEmpty != false {
            bind = inferPrimaryLetName(from: bodyLines)
        }
        guard let bind, !bind.isEmpty else { return nil }
        if bind.hasPrefix("(") { return nil }
        let available = Set(bodyLines.flatMap { line -> [String] in
            line.split { !$0.isLetter && !$0.isNumber && $0 != "_" }.map(String.init)
        })
        guard available.contains(bind) else { return nil }
        return "return \(bind)"
    }

    private static func bodyEndsWithReturn(_ lines: [String]) -> Bool {
        guard let last = lines.last?.trimmingCharacters(in: .whitespaces) else { return false }
        return last.hasPrefix("return")
    }

    private static let swiftTypeNames: Set<String> = [
        "String", "Int", "Int8", "Int16", "Int32", "Int64",
        "UInt", "UInt8", "UInt16", "UInt32", "UInt64",
        "Bool", "Void", "Any", "Double", "Float", "Data",
        "CGFloat", "URL", "NSError",
    ]

    /// 优先 `bind:(url, key)`；`out:(data: Data, keyData: Data)?` 用标签名；勿把 `out:(String, String)` 当成返回值名
    private static func tupleReturnStatement(for out: String, resultBind: String?, bodyLines: [String]) -> String? {
        let available = identifierSet(bodyLines)
        if let bind = resultBind?.trimmingCharacters(in: .whitespaces), bind.hasPrefix("(") {
            let names = tupleBindingNames(bind)
            if !names.isEmpty, names.allSatisfy({ available.contains($0) }) {
                return "return (\(names.joined(separator: ", ")))"
            }
        }
        var sig = out.trimmingCharacters(in: .whitespaces)
        if sig.hasSuffix("?") { sig.removeLast() }
        guard sig.hasPrefix("("), sig.hasSuffix(")") else { return nil }
        let inner = String(sig.dropFirst().dropLast())
        let parts = splitTopLevelComma(inner)
        let names = parts.compactMap { piece -> String? in
            let p = piece.trimmingCharacters(in: .whitespaces)
            if let colon = p.firstIndex(of: ":") {
                let label = String(p[..<colon]).trimmingCharacters(in: .whitespaces)
                guard !label.isEmpty, !swiftTypeNames.contains(label) else { return nil }
                return label
            }
            guard !swiftTypeNames.contains(p) else { return nil }
            return p.isEmpty ? nil : p
        }
        guard !names.isEmpty, names.allSatisfy({ available.contains($0) }) else { return nil }
        return "return (\(names.joined(separator: ", ")))"
    }

    private static func identifierSet(_ bodyLines: [String]) -> Set<String> {
        Set(bodyLines.flatMap { line -> [String] in
            line.split { !$0.isLetter && !$0.isNumber && $0 != "_" }.map(String.init)
        })
    }

    /// 闭包调用实参：默认用 `in:` 参数名；仅 `in:(_ view: UIView)` 在 UIView 子类中调用处传 `self`
    private static func closureCallSiteValue(for p: ParsedParam) -> String {
        if p.isInout { return "&\(p.name)" }
        let type = p.typeText.trimmingCharacters(in: .whitespaces)
        if p.name == "view", type.contains("UIView"), !type.contains("UIViewController") {
            return "self"
        }
        return p.name
    }

    /// `ko_*` 补 `self.`；`in:` 含 `UIView` 时把 `addSubview`/`bounds`/`layer`/`viewWithTag` 改到参数上
    private static func qualifyClosureBody(_ lines: [String], params: [ParsedParam]) -> [String] {
        var result = lines.map(qualifySelfInClosureBody)
        if let viewParam = params.first(where: {
            !$0.isInout
                && $0.typeText.contains("UIView")
                && !$0.typeText.contains("UIViewController")
        }) {
            result = result.map { qualifyViewParameterInClosureBody($0, paramName: viewParam.name) }
        }
        return result
    }

    private static func qualifyViewParameterInClosureBody(_ line: String, paramName: String) -> String {
        var s = line
        let p = paramName
        if s.contains("\(p).") { return s }
        for token in ["viewWithTag", "addSubview"] {
            if s.contains(token), !s.contains("\(p).\(token)") {
                s = s.replacingOccurrences(of: token, with: "\(p).\(token)")
            }
        }
        s = replaceWholeWord(s, "bounds", with: "\(p).bounds")
        s = replaceBareMemberAccess(s, member: "layer", with: "\(p).layer")
        return s
    }

    /// 只替换裸 `layer`（如 `layer.addSublayer`），不碰 `btn.layer` 等已有接收者
    private static func replaceBareMemberAccess(_ text: String, member: String, with replacement: String) -> String {
        guard let regex = try? NSRegularExpression(
            pattern: #"(?<!\w\.)\b\#(NSRegularExpression.escapedPattern(for: member))\b"#
        ) else {
            return text
        }
        let ns = text as NSString
        let range = NSRange(location: 0, length: ns.length)
        return regex.stringByReplacingMatches(in: text, range: range, withTemplate: replacement)
    }

    private static func replaceWholeWord(_ text: String, _ word: String, with replacement: String) -> String {
        guard let regex = try? NSRegularExpression(pattern: #"\b\#(NSRegularExpression.escapedPattern(for: word))\b"#) else {
            return text
        }
        let ns = text as NSString
        let range = NSRange(location: 0, length: ns.length)
        return regex.stringByReplacingMatches(in: text, range: range, withTemplate: replacement)
    }

    /// 实例方法闭包内所有 `ko_*` 调用需显式 `self.`（含行内 `(ko_get(...)` 等）
    private static func qualifySelfInClosureBody(_ line: String) -> String {
        var result = line
        var searchFrom = result.startIndex
        while searchFrom < result.endIndex,
              let range = result[searchFrom...].range(of: "ko_") {
            if range.lowerBound > result.startIndex {
                let before = result[result.index(before: range.lowerBound)]
                if before == "." {
                    searchFrom = range.upperBound
                    continue
                }
            }
            result.replaceSubrange(range, with: "self.ko_")
            searchFrom = result.index(range.lowerBound, offsetBy: 5)
        }
        return result
    }

    private static func splitTopLevelComma(_ text: String) -> [String] {
        var parts: [String] = []
        var current = ""
        var depth = 0
        for char in text {
            if char == "(" || char == "<" || char == "[" { depth += 1 }
            if char == ")" || char == ">" || char == "]" { depth -= 1 }
            if char == ",", depth == 0 {
                parts.append(current)
                current = ""
                continue
            }
            current.append(char)
        }
        if !current.isEmpty { parts.append(current) }
        return parts
    }
}
