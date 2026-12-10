import Foundation

enum KoRegroupBodyRewriter {
    static func rewrite(
        body: String,
        methodName: String,
        classPlan: KoRegroupClassPlan,
        routing: [String: KoRegroupMethodRoute],
        anchorMethods: Set<String>,
        regroupPlan: KoRegroupPlan,
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) -> String {
        var text = body.trimmingCharacters(in: .whitespacesAndNewlines)
        text = stripBraces(text)
        let kernelRef = kernelReference(for: classPlan)
        let sameClassMethods = Set(classPlan.methods.map { $0.method.name })

        if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            let bodyContext = KoRegroupBodyCallContext(
                methodName: methodName,
                classPlan: classPlan,
                routing: routing,
                anchorMethods: anchorMethods,
                regroupPlan: regroupPlan,
                callSiteCatalog: callSiteCatalog
            )
            text = KoRegroupBodySyntaxPipeline.rewrite(body: text, context: bodyContext)
            text = assistResidualCaptureText(text, classPlan: classPlan)
            text = text.replacingOccurrences(of: "-> VoidKoKernel", with: "-> Void\n        KoKernel")
            text = text.replacingOccurrences(of: "-> VoidKoR", with: "-> Void\n        KoR")
            for mainMethod in KoRegroupAnchor.kernelMainMethods {
                if sameClassMethods.contains(mainMethod) { continue }
                if let route = routing[mainMethod] {
                    text = replaceSelfCalls(
                        text,
                        method: mainMethod,
                        replacement: "\(route.accessPath).\(mainMethod)"
                    )
                }
            }
            for (method, route) in routing where method.hasPrefix("ko_") {
                if sameClassMethods.contains(method) { continue }
                text = replaceSelfCalls(
                    text,
                    method: method,
                    replacement: "\(route.accessPath).\(method)"
                )
            }
            text = rewriteObserverSelfReferences(text, regroupPlan: regroupPlan)
            if classPlan.form == .staticMethods {
                text = rewriteStaticKernelSelfInClosures(text)
            }
        } else {
            text = rewriteKernelStorageReferences(text)
            text = rewriteCallsWithTextReplace(
                text,
                methodName: methodName,
                classPlan: classPlan,
                routing: routing,
                anchorMethods: anchorMethods,
                regroupPlan: regroupPlan,
                kernelRef: kernelRef,
                sameClassMethods: sameClassMethods
            )
            text = KoRegroupBareAnchorQualifier.qualify(text, routing: routing)
            text = rewriteObserverSelfReferences(text, regroupPlan: regroupPlan)
        }

        if KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            text = KoRegroupObjcSyntaxRewriter.rewrite(
                source: text,
                plan: regroupPlan,
                owningClassName: classPlan.className,
                sameClassMethodNames: Set(classPlan.methods.map(\.method.name))
            )
        } else {
            text = KoRegroupObjcSelectorRewriter.rewrite(text, plan: regroupPlan)
            text = rewriteSameClassObjcRegistrations(text, classPlan: classPlan, regroupPlan: regroupPlan)
        }

        if !KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            for mainMethod in KoRegroupAnchor.kernelMainMethods {
                if sameClassMethods.contains(mainMethod) { continue }
                if routing[mainMethod] != nil { continue }
                text = replaceSelfCalls(text, method: mainMethod, replacement: "KoKernel.ko_shared.\(mainMethod)")
                text = replaceBareCalls(text, method: mainMethod, replacement: "KoKernel.ko_shared.\(mainMethod)")
            }
        }

        if !KoAstConfig.shared.callSiteV2.useAstOnlyCallRewrite {
            if classPlan.form == .staticMethods {
                text = normalizeStaticMethodBody(text, classPlan: classPlan, regroupPlan: regroupPlan)
                text = normalizeStaticHostPropertyReferences(text)
            } else {
                text = normalizeHostPropertyReferences(text, classPlan: classPlan)
                text = replaceBareKernelPropertyRefs(text, target: classPlan.koKernelPropertyName)
                text = text.replacingOccurrences(of: " \(kernelRef).", with: " self.\(kernelRef).")
                text = text.replacingOccurrences(of: "(\(kernelRef).", with: "(self.\(kernelRef).")
                if classPlan.typeKind != .class {
                    text = normalizeValueTypeMethodBody(text, classPlan: classPlan, regroupPlan: regroupPlan)
                }
            }
            text = KoRegroupCallSiteRewriter.rewrite(text, routing: routing)
            text = rewriteDelegateSelfAssignments(text, regroupPlan: regroupPlan)
        }

        text = KoRegroupNotificationObserverRepair.repair(text, regroupPlan: regroupPlan)
        text = KoRegroupFormattingFixer.repair(text, regroupPlan: regroupPlan)
        return text
    }

    /// AST capture  rewriter 未覆盖的粘行/复合 guard 形态（仅辅助，非主路径）。
    private static func assistResidualCaptureText(_ text: String, classPlan: KoRegroupClassPlan) -> String {
        guard classPlan.form == .staticMethods || classPlan.typeKind != .class else { return text }
        var result = text
        result = result.replacingOccurrences(of: "guard let self, ", with: "guard ")
        result = result.replacingOccurrences(of: "if let self, ", with: "if ")
        result = result.replacingOccurrences(of: "[weak self, ", with: "[")
        result = result.replacingOccurrences(of: ", weak self]", with: "]")
        result = result.replacingOccurrences(of: "[weak self]", with: "")
        return result
    }

    private static func rewriteKernelStorageReferences(_ text: String) -> String {
        var result = text
        let kernel = "KoKernel.ko_shared"
        for prop in KoRegroupAnchor.kernelPropertyRefs {
            result = result.replacingOccurrences(of: "self?.\(prop)", with: "\(kernel).\(prop)")
            result = result.replacingOccurrences(of: "self.\(prop)", with: "\(kernel).\(prop)")
            result = result.replacingOccurrences(of: ", \(prop)", with: ", \(kernel).\(prop)")
            result = result.replacingOccurrences(of: "(\(prop)", with: "(\(kernel).\(prop)")
            result = result.replacingOccurrences(
                of: #"(^|\s)\#(prop)\."#,
                with: "$1\(kernel).\(prop).",
                options: .regularExpression
            )
        }
        for method in KoRegroupSyncCluster.coreMethodNames {
            result = result.replacingOccurrences(of: "\(method)(self,", with: "\(method)(\(kernel),")
            result = result.replacingOccurrences(of: "\(method)(self ", with: "\(method)(\(kernel) ")
            result = result.replacingOccurrences(of: ".\(method)(self,", with: ".\(method)(\(kernel),")
        }
        return result
    }

    private static func normalizeStaticMethodBody(
        _ text: String,
        classPlan: KoRegroupClassPlan,
        regroupPlan: KoRegroupPlan
    ) -> String {
        var result = text
        result = result.replacingOccurrences(of: "[weak self, ", with: "[")
        result = result.replacingOccurrences(of: ", weak self]", with: "]")
        result = result.replacingOccurrences(of: "[weak self]", with: "")
        result = result.replacingOccurrences(of: "guard let self, ", with: "guard ")
        result = result.replacingOccurrences(of: "guard let self else { return }\n", with: "")
        result = result.replacingOccurrences(of: "guard let self else { return }", with: "")
        if result.contains("viewDraft"), result.contains("self.hash") {
            result = result.replacingOccurrences(
                of: #"\bself\.hash\b"#,
                with: "(viewDraft as AnyObject).hash",
                options: .regularExpression
            )
        }
        result = KoRegroupNotificationObserverRepair.repair(result, regroupPlan: regroupPlan)
        if let host = classPlan.hostContainer {
            let hostAccess = staticHostAccess(for: host)
            let props = [host.kernelPropertyName, classPlan.koKernelPropertyName]
            for prop in Set(props) where !prop.isEmpty {
                result = replaceBarePattern(result, token: "\(prop).", replacement: "\(hostAccess).")
            }
        }
        return result
    }

    private static func normalizeValueTypeMethodBody(
        _ text: String,
        classPlan: KoRegroupClassPlan,
        regroupPlan: KoRegroupPlan
    ) -> String {
        var result = text
        let selfAccess: String
        switch classPlan.form {
        case .singleton:
            selfAccess = "\(classPlan.className).\(classPlan.koSingletonName)"
        case .instance, .staticMethods:
            selfAccess = "self"
        }
        result = result.replacingOccurrences(of: "[weak self, ", with: "[")
        result = result.replacingOccurrences(of: ", weak self]", with: "]")
        result = result.replacingOccurrences(of: "[weak self]", with: "")
        result = result.replacingOccurrences(of: "guard let self else { return }\n", with: "")
        result = result.replacingOccurrences(of: "guard let self else { return }", with: "")
        result = KoRegroupNotificationObserverRepair.repair(result, regroupPlan: regroupPlan)
        if selfAccess != "self" {
            result = result.replacingOccurrences(of: "self.", with: "\(selfAccess).")
            result = result.replacingOccurrences(of: "self?", with: selfAccess)
        }
        return result
    }

    private static func staticHostAccess(for host: KoRegroupHostContext) -> String {
        KoRegroupHolderAccess.staticHostAccess(for: host, kernelProperty: host.kernelPropertyName)
    }

    private static func normalizeStaticHostPropertyReferences(_ text: String) -> String {
        var result = text
        let pool = [
            "ko_host", "ko_ctx", "ko_core", "ko_root", "ko_base", "ko_link", "ko_ref", "ko_node", "ko_hub", "ko_bridge",
        ]
        for name in pool {
            result = result.replacingOccurrences(of: "self.\(name).", with: "KoKernel.ko_shared.")
            result = result.replacingOccurrences(of: "self?.\(name).", with: "KoKernel.ko_shared.")
        }
        for index in 0..<100 {
            let numbered = "ko_host\(index)"
            result = result.replacingOccurrences(of: "self.\(numbered).", with: "KoKernel.ko_shared.")
            result = result.replacingOccurrences(of: "self?.\(numbered).", with: "KoKernel.ko_shared.")
            result = replaceBarePattern(result, token: "\(numbered).", replacement: "KoKernel.ko_shared.")
        }
        return result
    }

    private static func normalizeHostPropertyReferences(_ text: String, classPlan: KoRegroupClassPlan) -> String {
        var result = text
        let target = classPlan.koKernelPropertyName
        let pool = [
            "ko_host", "ko_ctx", "ko_core", "ko_root", "ko_base", "ko_link", "ko_ref", "ko_node", "ko_hub", "ko_bridge",
        ]
        for name in pool where name != target {
            result = result.replacingOccurrences(of: "self.\(name).", with: "self.\(target).")
            result = result.replacingOccurrences(of: "self?.\(name).", with: "self?.\(target).")
        }
        for index in 0..<100 {
            let numbered = "ko_host\(index)"
            if numbered == target { continue }
            result = result.replacingOccurrences(of: "self.\(numbered).", with: "self.\(target).")
            result = result.replacingOccurrences(of: "self?.\(numbered).", with: "self?.\(target).")
        }
        return result
    }

    private static func replaceBareKernelPropertyRefs(_ text: String, target: String) -> String {
        var result = text
        let pool = [
            "ko_host", "ko_ctx", "ko_core", "ko_root", "ko_base", "ko_link", "ko_ref", "ko_node", "ko_hub", "ko_bridge",
        ]
        for name in pool where name != target {
            result = replaceBarePattern(result, token: "\(name).", replacement: "self.\(target).")
        }
        for index in 0..<100 {
            let numbered = "ko_host\(index)"
            if numbered == target { continue }
            result = replaceBarePattern(result, token: "\(numbered).", replacement: "self.\(target).")
        }
        return result
    }

    static func kernelReference(for classPlan: KoRegroupClassPlan) -> String {
        switch classPlan.form {
        case .singleton, .instance:
            return classPlan.koKernelPropertyName
        case .staticMethods:
            return "KoKernel.ko_shared"
        }
    }

    private static func rewriteCallsWithTextReplace(
        _ text: String,
        methodName: String,
        classPlan: KoRegroupClassPlan,
        routing: [String: KoRegroupMethodRoute],
        anchorMethods: Set<String>,
        regroupPlan: KoRegroupPlan,
        kernelRef: String,
        sameClassMethods: Set<String>
    ) -> String {
        var text = text
        let sortedNames = routing.keys.sorted { $0.count > $1.count }

        for name in sortedNames {
            guard name != methodName else { continue }
            if anchorMethods.contains(name) || KoRegroupAnchor.kernelStateMethods.contains(name) {
                if let route = routing[name], !sameClassMethods.contains(name) {
                    let target = "\(route.accessPath).\(name)"
                    text = replaceSelfCalls(text, method: name, replacement: target)
                    text = replaceBareCalls(text, method: name, replacement: target)
                } else {
                    text = replaceSelfCalls(text, method: name, replacement: "\(kernelRef).\(name)")
                }
                continue
            }
            if sameClassMethods.contains(name) {
                let localAccess = sameClassAccess(classPlan: classPlan, method: name)
                text = replaceBareCalls(text, method: name, replacement: localAccess)
                text = replaceSelfCalls(text, method: name, replacement: localAccess)
                continue
            }
            guard let route = routing[name] else { continue }
            text = replaceSelfCalls(text, method: name, replacement: "\(route.accessPath).\(name)")
            if regroupPlan.objcMethodRouting[name] == nil {
                text = replaceBareCalls(text, method: name, replacement: "\(route.accessPath).\(name)")
            }
        }

        for anchor in KoRegroupAnchor.kernelStateMethods {
            guard !sameClassMethods.contains(anchor) else { continue }
            let target: String
            if let route = routing[anchor], !sameClassMethods.contains(anchor) {
                target = "\(route.accessPath).\(anchor)"
            } else {
                target = "\(kernelRef).\(anchor)"
            }
            text = replaceSelfCalls(text, method: anchor, replacement: target)
        }

        text = qualifyBareRoutedCalls(
            text,
            routing: routing,
            methods: KoRegroupSyncCluster.coreMethodNames
        )
        return text
    }

    private static func qualifyBareRoutedCalls(
        _ text: String,
        routing: [String: KoRegroupMethodRoute],
        methods: Set<String>
    ) -> String {
        var result = text
        for method in methods {
            guard let route = routing[method] else { continue }
            let replacement = "\(route.accessPath).\(method)"
            result = replaceBarePattern(result, token: "\(method)(", replacement: "\(replacement)(")
        }
        return result
    }

    private static func replaceBareCalls(_ text: String, method: String, replacement: String) -> String {
        var result = text
        result = replaceBarePattern(result, token: "\(method)(", replacement: "\(replacement)(")
        result = replaceBarePattern(result, token: "\(method) (", replacement: "\(replacement) (")
        result = replaceBarePattern(result, token: "\(method) {", replacement: "\(replacement) {")
        return result
    }

    private static func replaceBarePattern(_ text: String, token: String, replacement: String) -> String {
        var result = text
        var searchStart = result.startIndex
        while let range = result.range(of: token, range: searchStart..<result.endIndex) {
            if range.lowerBound > result.startIndex {
                let before = result[result.index(before: range.lowerBound)]
                if before == "." || before.isLetter || before.isNumber || before == ")" {
                    searchStart = range.upperBound
                    continue
                }
                if before.isWhitespace, isBareCallAfterIdentifier(in: result, before: range.lowerBound) {
                    searchStart = range.upperBound
                    continue
                }
            }
            result.replaceSubrange(range, with: replacement)
            searchStart = result.index(range.lowerBound, offsetBy: replacement.count, limitedBy: result.endIndex) ?? result.endIndex
        }
        return result
    }

    /// Skip `uuid ko_orderLog(` after glued lines — not a bare call at statement boundary.
    private static func isBareCallAfterIdentifier(in text: String, before tokenStart: String.Index) -> Bool {
        KoRegroupTextReplace.isBareCallAfterIdentifier(in: text, before: tokenStart)
    }

    private static func stripBraces(_ text: String) -> String {
        var t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if t.hasPrefix("{") { t.removeFirst() }
        if t.hasSuffix("}") { t.removeLast() }
        return t.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private static func replaceSelfCalls(_ text: String, method: String, replacement: String) -> String {
        var result = text
        let patterns: [(String, String)] = [
            ("self?.\(method)(", "\(replacement)("),
            ("self.\(method)(", "\(replacement)("),
            ("self?.\(method) (", "\(replacement) ("),
            ("self.\(method) (", "\(replacement) ("),
            ("self?.\(method) {", "\(replacement) {"),
            ("self.\(method) {", "\(replacement) {"),
        ]
        for (pattern, repl) in patterns {
            result = replaceSelfCallPattern(result, pattern: pattern, replacement: repl)
        }
        return result
    }

    /// Avoid rewriting `delegate = self.ko_foo(` into a routed call on the delegate assignment line.
    private static func replaceSelfCallPattern(_ text: String, pattern: String, replacement: String) -> String {
        var result = text
        var searchStart = result.startIndex
        while let range = result.range(of: pattern, range: searchStart..<result.endIndex) {
            if isDelegateSelfCall(in: result, at: range.lowerBound) {
                searchStart = range.upperBound
                continue
            }
            result.replaceSubrange(range, with: replacement)
            searchStart = result.index(range.lowerBound, offsetBy: replacement.count, limitedBy: result.endIndex) ?? result.endIndex
        }
        return result
    }

    private static func isDelegateSelfCall(in text: String, at matchStart: String.Index) -> Bool {
        guard matchStart > text.startIndex else { return false }
        var lineStart = matchStart
        while lineStart > text.startIndex {
            let prev = text.index(before: lineStart)
            if text[prev] == "\n" { break }
            lineStart = prev
        }
        let linePrefix = String(text[lineStart..<matchStart])
        return linePrefix.contains(".delegate = self.") || linePrefix.contains("?.delegate = self.")
    }

    private static func sameClassAccess(classPlan: KoRegroupClassPlan, method: String) -> String {
        switch classPlan.form {
        case .staticMethods:
            return "\(classPlan.className).\(method)"
        case .singleton, .instance:
            return "self.\(method)"
        }
    }

    private static func delegateAccess(for protocolName: String, regroupPlan: KoRegroupPlan) -> String? {
        KoRegroupDelegateAccess.target(forProtocol: protocolName, plan: regroupPlan)
    }

    static func rewriteObserverSelfReferences(_ text: String, regroupPlan: KoRegroupPlan) -> String {
        var result = text
        guard let paymentObserver = delegateAccess(for: "SKPaymentTransactionObserver", regroupPlan: regroupPlan)
        else { return result }
        result = result.replacingOccurrences(
            of: "SKPaymentQueue.default().add(self)",
            with: "SKPaymentQueue.default().add(\(paymentObserver))"
        )
        if result.contains("SKPaymentQueue") {
            result = result.replacingOccurrences(of: ".add(self)", with: ".add(\(paymentObserver))")
        }
        result = replaceBarePattern(
            result,
            token: "paymentQueue(SKPaymentQueue.default(), updatedTransactions:",
            replacement: "\(paymentObserver).paymentQueue(SKPaymentQueue.default(), updatedTransactions:"
        )

        let scriptHandler = delegateAccess(for: "WKScriptMessageHandler", regroupPlan: regroupPlan)
        if let scriptHandler {
            result = result.replacingOccurrences(of: ".add(self, name:", with: ".add(\(scriptHandler), name:")
        }
        return result
    }

    /// Static regroup shells invoking `(KoKernel) ->` builders with `self` after KoKernel instance methods move.
    static func rewriteStaticKernelSelfInClosures(_ text: String) -> String {
        guard text.contains("(KoKernel) ->") else { return text }
        guard let regex = try? NSRegularExpression(pattern: #"\]\(self\)"#) else { return text }
        let ns = text as NSString
        return regex.stringByReplacingMatches(
            in: text,
            range: NSRange(location: 0, length: ns.length),
            withTemplate: "](KoKernel.ko_shared)"
        )
    }

    static func rewriteDelegateSelfAssignments(_ text: String, regroupPlan: KoRegroupPlan) -> String {
        var result = text
        let wrongRHS = #"(?!nil\b|KoKernel\.ko_shared\.ko_)[^;\n]+"#
        let rules: [(String, String)] = [
            (#"(\bnavigationDelegate)\s*=\s*\#(wrongRHS)"#, "WKNavigationDelegate"),
            (#"(\buiDelegate)\s*=\s*\#(wrongRHS)"#, "WKUIDelegate"),
            (#"(\brequest\.delegate)\s*=\s*\#(wrongRHS)"#, "SKProductsRequestDelegate"),
            (#"(\bbuilt\.delegate)\s*=\s*\#(wrongRHS)"#, "SKProductsRequestDelegate"),
            (#"(\bpending\.delegate)\s*=\s*\#(wrongRHS)"#, "SKProductsRequestDelegate"),
            (#"([\w\.?\!]*activeRequest[^\n=]*\.delegate)\s*=\s*\#(wrongRHS)"#, "SKProductsRequestDelegate"),
            (#"([\w\.?\?]*ProductsRequest[^\n=]*\.delegate)\s*=\s*\#(wrongRHS)"#, "SKProductsRequestDelegate"),
            (#"([\w\.?\?]*interactivePopGestureRecognizer\?\.delegate)\s*=\s*\#(wrongRHS)"#, "UIGestureRecognizerDelegate"),
            (#"(\bcfg\?\.delegate)\s*=\s*\#(wrongRHS)"#, "AdjustDelegate"),
        ]
        for (pattern, protocolName) in rules {
            guard let target = delegateAccess(for: protocolName, regroupPlan: regroupPlan) else { continue }
            guard let regex = try? NSRegularExpression(pattern: pattern) else { continue }
            let ns = result as NSString
            let matches = regex.matches(in: result, range: NSRange(location: 0, length: ns.length))
            for match in matches.reversed() {
                guard match.numberOfRanges >= 2 else { continue }
                let lhsRange = match.range(at: 1)
                let lhs = ns.substring(with: lhsRange)
                let replacement = "\(lhs) = \(target)"
                let fullRange = match.range(at: 0)
                result = ns.replacingCharacters(in: fullRange, with: replacement)
            }
        }
        return result
    }

    private static func rewriteSameClassObjcRegistrations(
        _ text: String,
        classPlan: KoRegroupClassPlan,
        regroupPlan: KoRegroupPlan
    ) -> String {
        var result = text
        for plan in classPlan.methods {
            let name = plan.method.name
            guard let route = regroupPlan.objcMethodRouting[name],
                  route.className == classPlan.className else { continue }
            let pairs: [(String, String)] = [
                (
                    "addTarget(\(route.targetAccessPath), action: #selector(\(route.selectorType).\(name)",
                    "addTarget(self, action: #selector(\(name)"
                ),
                (
                    "addObserver(\(route.targetAccessPath), selector: #selector(\(route.selectorType).\(name)",
                    "addObserver(self, selector: #selector(\(name)"
                ),
                (
                    "target: \(route.targetAccessPath), action: #selector(\(route.selectorType).\(name)",
                    "target: self, action: #selector(\(name)"
                ),
            ]
            for (from, to) in pairs {
                result = result.replacingOccurrences(of: from, with: to)
            }
        }
        return result
    }
}

enum KoRegroupGenerator {
    static func generateClassFile(
        plan: KoRegroupClassPlan,
        regroupPlan: KoRegroupPlan,
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) -> String {
        var lines: [String] = []
        lines.append(contentsOf: plan.imports.sorted())
        if !plan.imports.isEmpty { lines.append("") }
        if let protoLines = KoRegroupProtocolHolder.protocolLines(
            for: plan,
            allClasses: regroupPlan.classes,
            hostFacadePatch: regroupPlan.hostFacadePatches.first { $0.hostClassName == plan.className },
            containerPatch: regroupPlan.containerPatches.first { $0.containerClassName == plan.className }
        ) {
            lines.append(contentsOf: protoLines)
            lines.append("")
        }
        lines.append(contentsOf: generateClassBodyLines(
            plan: plan,
            regroupPlan: regroupPlan,
            callSiteCatalog: callSiteCatalog
        ))
        lines.append("}")
        return lines.joined(separator: "\n") + "\n"
    }

    static func generateClassBlock(
        plan: KoRegroupClassPlan,
        regroupPlan: KoRegroupPlan,
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) -> String {
        var lines: [String] = [""]
        lines.append(contentsOf: generateClassBodyLines(
            plan: plan,
            regroupPlan: regroupPlan,
            callSiteCatalog: callSiteCatalog
        ))
        lines.append("}")
        return lines.joined(separator: "\n") + "\n"
    }

    /// regroup phase=wrap：仅替换类型块内 `ko_*` 方法段（保留属性 / init 等结构）。
    static func generateMethodsSection(plan: KoRegroupClassPlan, regroupPlan: KoRegroupPlan) -> String {
        var lines: [String] = []
        let isStatic = plan.form == .staticMethods
        for methodPlan in plan.methods {
            if let comment = methodPlan.comment {
                lines.append("    // \(comment)")
            }
            let companionImpl = KoRegroupMethodPairing.implCompanionName(for: methodPlan.method.name)
            let hasCompanionImpl = companionImpl.map { name in
                plan.methods.contains { $0.method.name == name }
            } ?? false
            let skipPeerImpl = hasCompanionImpl && !methodPlan.method.name.hasSuffix("Impl")
            lines.append(contentsOf: generateMethod(
                methodPlan: methodPlan,
                classPlan: plan,
                regroupPlan: regroupPlan,
                isStatic: isStatic,
                skipPeerImpl: skipPeerImpl
            ))
            lines.append("")
        }
        lines.append(contentsOf: generateMissingPublicCompanionWrappers(plan: plan, regroupPlan: regroupPlan))
        return lines.joined(separator: "\n")
    }

    private static func generateClassBodyLines(
        plan: KoRegroupClassPlan,
        regroupPlan: KoRegroupPlan,
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) -> [String] {
        var lines: [String] = []
        let inherits = typeOpeningInherits(for: plan)
        lines.append(plan.typeKind.openingLine(name: plan.className, inherits: inherits))

        switch plan.form {
        case .singleton:
            if plan.needsExplicitSuperInit {
                if let superclass = plan.superclass {
                    lines.append(contentsOf: KoRegroupSystemSuperclass.singletonInitLines(superclass: superclass))
                } else {
                    lines.append("    private override init() {")
                    lines.append("        super.init()")
                    lines.append("    }")
                }
                lines.append("")
            }
            lines.append("    static let \(plan.koSingletonName) = \(plan.className)()")
            lines.append("    var \(plan.koKernelPropertyName): KoKernel { KoKernel.ko_shared }")
            lines.append("")
        case .instance:
            lines.append("    var \(plan.koKernelPropertyName): KoKernel")
            lines.append("")
            lines.append("    init(\(plan.initParamName): KoKernel) {")
            lines.append("        self.\(plan.koKernelPropertyName) = \(plan.initParamName)")
            if plan.needsExplicitSuperInit {
                if let superclass = plan.superclass {
                    lines.append(contentsOf: KoRegroupSystemSuperclass.instanceSuperCallLines(superclass: superclass))
                } else {
                    lines.append("        super.init()")
                }
            }
            lines.append("    }")
            lines.append(contentsOf: KoRegroupSystemSuperclass.instanceCoderInitBlock(superclass: plan.superclass))
            lines.append("")
        case .staticMethods:
            break
        }

        for methodPlan in plan.methods {
            if let comment = methodPlan.comment {
                lines.append("    // \(comment)")
            }
            let companionImpl = KoRegroupMethodPairing.implCompanionName(for: methodPlan.method.name)
            let hasCompanionImpl = companionImpl.map { name in
                plan.methods.contains { $0.method.name == name }
            } ?? false
            let skipPeerImpl = hasCompanionImpl && !methodPlan.method.name.hasSuffix("Impl")
            lines.append(contentsOf: generateMethod(
                methodPlan: methodPlan,
                classPlan: plan,
                regroupPlan: regroupPlan,
                isStatic: plan.form == .staticMethods,
                skipPeerImpl: skipPeerImpl,
                callSiteCatalog: callSiteCatalog
            ))
            lines.append("")
        }
        lines.append(contentsOf: generateMissingPublicCompanionWrappers(plan: plan, regroupPlan: regroupPlan))
        return lines
    }

    /// Emit `ko_set` when the plan only contains `ko_setImpl` (layer-2 sync-cluster split).
    private static func generateMissingPublicCompanionWrappers(
        plan: KoRegroupClassPlan,
        regroupPlan: KoRegroupPlan
    ) -> [String] {
        let isStatic = plan.form == .staticMethods
        let staticPrefix = isStatic ? "static " : ""
        let selfPrefix = isStatic ? "" : "self."
        let methodNames = Set(plan.methods.map(\.method.name))
        var lines: [String] = []

        for methodPlan in plan.methods where methodPlan.method.name.hasSuffix("Impl") {
            let publicName = String(methodPlan.method.name.dropLast(4))
            guard publicName.hasPrefix("ko_"), !methodNames.contains(publicName) else { continue }
            let method = methodPlan.method
            let signature = buildSignature(
                name: publicName,
                params: method.params,
                returnTypeText: method.returnTypeText
            )
            let implArgs = implCallArgs(methodPlan: methodPlan, classPlan: plan, regroupPlan: regroupPlan)
            let hasReturn = method.returnTypeText != nil
            let returnPrefix = hasReturn ? "return " : ""
            lines.append("    \(staticPrefix)func \(signature) {")
            lines.append("        \(returnPrefix)\(selfPrefix)\(method.name)(\(implArgs))")
            lines.append("    }")
            lines.append("")
        }
        return lines
    }

    static func generateDelegateFile(plan: KoRegroupDelegateClassPlan, regroupPlan: KoRegroupPlan) -> String {
        var lines: [String] = []
        lines.append(contentsOf: plan.imports.sorted())
        if !plan.imports.isEmpty { lines.append("") }
        lines.append(generateDelegateClassBlock(plan: plan, regroupPlan: regroupPlan))
        return lines.joined(separator: "\n") + "\n"
    }

    static func generateDelegateClassBlock(
        plan: KoRegroupDelegateClassPlan,
        regroupPlan: KoRegroupPlan,
        callSiteCatalog: KoCallSitePlanCatalog = .empty,
        returnIndex: KoRegroupDelegateReturnIndex = KoRegroupDelegateReturnIndex(
            logicReturnTypes: [:],
            carrierPayloadByStruct: [:]
        )
    ) -> String {
        var lines: [String] = []
        let protoList = plan.protocols.joined(separator: ", ")
        lines.append("final class \(plan.className): NSObject, \(protoList) {")
        lines.append("    var \(plan.koKernelPropertyName): KoKernel")
        lines.append("")
        lines.append("    init(\(plan.initParamName): KoKernel) {")
        lines.append("        self.\(plan.koKernelPropertyName) = \(plan.initParamName)")
        lines.append("        super.init()")
        lines.append("    }")
        lines.append("")

        for method in plan.systemMethods {
            if let comment = method.comment {
                lines.append("    \(comment)")
            }
            if method.methodName == "webView", method.sourceText.contains("requestMediaCapturePermissionFor") {
                lines.append("    @available(iOS 15.0, *)")
                lines.append("    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {")
                lines.append("        decisionHandler(.grant)")
                lines.append("    }")
            } else if KoRegroupDelegateHardcodedStub.matches(method),
                      let stubBody = KoRegroupDelegateHardcodedStub.bodyLines(
                          signatureText: method.signatureText,
                          sourceText: method.sourceText
                      )
            {
                lines.append("    func \(delegateSignature(methodName: method.methodName, signatureText: method.signatureText)) {")
                for line in stubBody {
                    lines.append("        \(line)")
                }
                lines.append("    }")
            } else if let logic = method.logicMethod {
                let target = regroupPlan.methodRouting[logic].map(\.accessPath) ?? "\(plan.koKernelPropertyName).\(logic)"
                lines.append("    func \(delegateSignature(methodName: method.methodName, signatureText: method.signatureText)) {")
                let route = regroupPlan.methodRouting[logic]
                let suffix = KoRegroupDelegateCallBuilder.callSuffix(
                    for: method,
                    logicMethod: logic,
                    route: route,
                    callSiteCatalog: callSiteCatalog
                )
                let call = "\(target).\(logic)\(suffix)"
                let body = KoRegroupDelegateReturnForward.forwardStatement(
                    call: call,
                    delegateMethod: method,
                    logicMethod: logic,
                    index: returnIndex
                )
                if method.methodName == "productsRequest" {
                    lines.append("        DispatchQueue.main.async {")
                    lines.append("            _ = \(call)")
                    lines.append("        }")
                } else {
                    lines.append("        \(body)")
                }
                lines.append("    }")
            }
            lines.append("")
        }

        lines.append("}")
        return lines.joined(separator: "\n")
    }

    private static func delegateSignature(methodName: String, signatureText: String) -> String {
        var sig = signatureText.trimmingCharacters(in: .whitespacesAndNewlines)
        if sig.hasPrefix("func ") { sig.removeFirst(5) }
        if sig.hasPrefix(methodName) { return sig }
        if sig.hasPrefix("(") { return methodName + sig }
        return methodName + sig
    }

    static func generateWrappedMethodBlock(
        methodPlan: KoRegroupMethodPlan,
        classPlan: KoRegroupClassPlan,
        regroupPlan: KoRegroupPlan,
        isStatic: Bool,
        skipPeerImpl: Bool = false,
        skipBodyRewrite: Bool = false
    ) -> [String] {
        generateMethod(
            methodPlan: methodPlan,
            classPlan: classPlan,
            regroupPlan: regroupPlan,
            isStatic: isStatic,
            skipPeerImpl: skipPeerImpl,
            skipBodyRewrite: skipBodyRewrite
        )
    }

    private static func generateMethod(
        methodPlan: KoRegroupMethodPlan,
        classPlan: KoRegroupClassPlan,
        regroupPlan: KoRegroupPlan,
        isStatic: Bool,
        skipPeerImpl: Bool = false,
        skipBodyRewrite: Bool = false,
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) -> [String] {
        let staticPrefix = isStatic ? "static " : ""
        let selfPrefix = isStatic ? "" : "self."
        let method = methodPlan.method
        let rawImplBody: String
        if skipBodyRewrite {
            rawImplBody = stripMethodBody(method.bodyText)
        } else {
            var body = KoRegroupBodyRewriter.rewrite(
                body: method.bodyText,
                methodName: method.name,
                classPlan: classPlan,
                routing: regroupPlan.methodRouting,
                anchorMethods: regroupPlan.anchorMethods,
                regroupPlan: regroupPlan,
                callSiteCatalog: callSiteCatalog
            )
            if method.returnTypeText != nil {
                body = KoRegroupBodyBareReturnFixup.repair(
                    body: body,
                    returnTypeText: method.returnTypeText
                )
            }
            rawImplBody = body
        }
        let signature = buildSignature(
            name: method.name,
            params: method.params,
            returnTypeText: method.returnTypeText
        )
        let implSig = buildSignature(
            name: method.name + "Impl",
            params: method.params,
            returnTypeText: method.returnTypeText
        )

        let hasReturn = method.returnTypeText != nil
        let returnPrefix = hasReturn ? "return " : ""
        let objcPrefix = method.hasObjcAttribute || method.name.hasPrefix("ko_objc_") ? "@objc " : ""
        let implBody = KoAvailabilitySupport.wrapMethodBodyIfNeeded(
            body: rawImplBody,
            availabilityAttributes: method.availabilityAttributes,
            returnTypeText: method.returnTypeText
        )

        switch methodPlan.wrapStyle {
        case .direct:
            return [
                "    \(objcPrefix)\(staticPrefix)func \(signature) {",
                indent(implBody, level: 2),
                "    }",
            ]
        case .syntheticParams:
            let fullSig = buildSignature(
                name: method.name,
                params: method.params,
                returnTypeText: method.returnTypeText,
                syntheticParams: methodPlan.syntheticParams
            )
            let implArgs = implCallArgs(methodPlan: methodPlan, classPlan: classPlan, regroupPlan: regroupPlan)
            let insertLines = KoParamUseTemplateLoader.wrappedInsertLines(for: methodPlan.syntheticParams)
            let syntheticNameList = methodPlan.syntheticParams.map(\.name).joined(separator: ", ")
            var syntheticLines = [
                "    // regroup: syntheticParams wrapper",
                "    \(staticPrefix)func \(fullSig) {",
                "        // 合成参数:\(syntheticNameList)",
            ]
            for line in insertLines {
                syntheticLines.append("        \(line)")
            }
            if !insertLines.isEmpty {
                syntheticLines.append("")
            }
            syntheticLines.append("        \(returnPrefix)\(selfPrefix)\(method.name)Impl(\(implArgs))")
            syntheticLines.append("    }")
            if skipPeerImpl { return syntheticLines }
            syntheticLines.append("")
            syntheticLines.append("    \(staticPrefix)func \(implSig) {")
            syntheticLines.append(indent(implBody, level: 2))
            syntheticLines.append("    }")
            return syntheticLines
        case .implWrapper:
            let implArgs = implCallArgs(methodPlan: methodPlan, classPlan: classPlan, regroupPlan: regroupPlan)
            var wrapperLines = [
                "    \(staticPrefix)func \(signature) {",
                "        \(returnPrefix)\(selfPrefix)\(method.name)Impl(\(implArgs))",
                "    }",
            ]
            if skipPeerImpl { return wrapperLines }
            wrapperLines.append("")
            wrapperLines.append("    \(staticPrefix)func \(implSig) {")
            wrapperLines.append(indent(implBody, level: 2))
            wrapperLines.append("    }")
            return wrapperLines
        case .newWrapper:
            return generateNewWrapperMethodLines(methodPlan: methodPlan, isStatic: isStatic)
        }
    }

    /// `ko_xNew(args, synth…) { …; ko_x(args) }` — 原 `ko_x` 由调用方保留，不在此生成。
    static func generateNewWrapperMethodLines(
        methodPlan: KoRegroupMethodPlan,
        isStatic: Bool
    ) -> [String] {
        let method = methodPlan.method
        let wrapperName = KoRegroupWrapNaming.wrapperName(for: method.name)
        let staticPrefix = isStatic ? "static " : ""
        let selfPrefix = isStatic ? "" : "self."
        let fullSig = buildSignature(
            name: wrapperName,
            params: method.params,
            returnTypeText: method.returnTypeText,
            syntheticParams: methodPlan.syntheticParams
        )
        let innerArgs = KoRegroupHostFacadeBuilder.callArgs(fromDeclarationParams: method.params)
        let hasReturn = method.returnTypeText != nil
        let returnPrefix = hasReturn ? "return " : ""
        let insertLines = KoParamUseTemplateLoader.wrappedInsertLines(for: methodPlan.syntheticParams)
        let syntheticNameList = methodPlan.syntheticParams.map(\.name).joined(separator: ", ")
        var lines = [
            "    // regroup wrap: \(wrapperName) → \(method.name)",
            "    \(staticPrefix)func \(fullSig) {",
        ]
        if !methodPlan.syntheticParams.isEmpty {
            lines.append("        // 合成参数:\(syntheticNameList)")
        }
        for line in insertLines {
            lines.append("        \(line)")
        }
        if !insertLines.isEmpty {
            lines.append("")
        }
        if innerArgs.isEmpty {
            lines.append("        \(returnPrefix)\(selfPrefix)\(method.name)()")
        } else {
            lines.append("        \(returnPrefix)\(selfPrefix)\(method.name)(\(innerArgs))")
        }
        lines.append("    }")
        return lines
    }

    private static func stripMethodBody(_ body: String) -> String {
        var text = body.trimmingCharacters(in: .whitespacesAndNewlines)
        if text.hasPrefix("{") { text.removeFirst() }
        if text.hasSuffix("}") { text.removeLast() }
        return text.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func declarationSignature(for plan: KoRegroupMethodPlan) -> String {
        buildSignature(
            name: plan.method.name,
            params: plan.method.params,
            returnTypeText: plan.method.returnTypeText
        )
    }

    private static func isClosureLike(_ spec: KoParamSpec) -> Bool {
        spec.isClosure || spec.typeText.contains("->")
    }

    private static func buildSignature(
        name: String,
        params: [KoParamSpec],
        returnTypeText: String?,
        syntheticParams: [KoParamSpec] = []
    ) -> String {
        let regular = params.filter { !isClosureLike($0) }
        let closures = params.filter(isClosureLike)
        let merged = insertSynthetic(syntheticParams, into: regular)
        let all = merged + closures
        let paramText = formatParams(all)
        let ret = returnTypeText.map { " -> \($0)" } ?? ""
        if paramText.isEmpty { return "\(name)()\(ret)" }
        return "\(name)(\(paramText))\(ret)"
    }

    private static func insertSynthetic(_ synthetic: [KoParamSpec], into params: [KoParamSpec]) -> [KoParamSpec] {
        guard !synthetic.isEmpty else { return params }
        var result = params
        for item in synthetic {
            result.append(item)
        }
        return result
    }

    private static func formatParams(_ params: [KoParamSpec]) -> String {
        params.map { spec in
            let defaultVal = spec.signatureDefaultSuffix
            if spec.label == "_" {
                return "_ \(spec.name): \(spec.typeText)\(defaultVal)"
            }
            if spec.label == spec.name {
                return "\(spec.name): \(spec.typeText)\(defaultVal)"
            }
            return "\(spec.label) \(spec.name): \(spec.typeText)\(defaultVal)"
        }.joined(separator: ", ")
    }

    private static func fullSignature(name: String, signatureText: String) -> String {
        var sig = signatureText.trimmingCharacters(in: .whitespacesAndNewlines)
        if sig.hasPrefix("func ") { sig.removeFirst(5) }
        if sig.hasPrefix(name) { return sig }
        if sig.hasPrefix("(") { return name + sig }
        return name + sig
    }

    private static func implSignature(name: String, signatureText: String) -> String {
        let full = fullSignature(name: name, signatureText: signatureText)
        guard full.hasPrefix(name) else { return name + "Impl" + full }
        return name + "Impl" + String(full.dropFirst(name.count))
    }

    private static func syntheticParamSignature(_ params: [KoParamSpec]) -> String {
        params.map { spec in
            let defaultVal = spec.signatureDefaultSuffix
            if spec.label == "_" {
                return "_ \(spec.name): \(spec.typeText)\(defaultVal)"
            }
            if spec.label == spec.name {
                return "\(spec.name): \(spec.typeText)\(defaultVal)"
            }
            return "\(spec.label) \(spec.name): \(spec.typeText)\(defaultVal)"
        }.joined(separator: ", ")
    }

    private static func appendParams(to signature: String, extra: String) -> String {
        guard !extra.isEmpty else { return signature }
        if let arrow = signature.range(of: " -> ") {
            let paramsPart = signature[..<arrow.lowerBound]
            let returnPart = signature[arrow.lowerBound...]
            if paramsPart.hasSuffix(")") {
                return String(paramsPart.dropLast()) + ", \(extra))" + returnPart
            }
        }
        if signature.contains("()") {
            return signature.replacingOccurrences(of: "()", with: "(\(extra))")
        }
        if signature.hasSuffix(")"), signature.contains("(") {
            return String(signature.dropLast()) + ", \(extra))"
        }
        return signature + ", \(extra)"
    }

    private static func callArgs(from params: [KoParamSpec]) -> String {
        params.map { spec in
            let expr = callArgExpression(for: spec)
            if spec.label == "_" { return expr }
            return "\(spec.label): \(expr)"
        }.joined(separator: ", ")
    }

    private static func callArgExpression(for spec: KoParamSpec) -> String {
        if spec.isInout { return "&\(spec.name)" }
        return spec.name
    }

    private static func implCallArgs(
        methodPlan: KoRegroupMethodPlan,
        classPlan: KoRegroupClassPlan,
        regroupPlan: KoRegroupPlan
    ) -> String {
        let methodName = methodPlan.method.name
        let lookupName = methodName.hasSuffix("Impl") ? String(methodName.dropLast(4)) : methodName
        let syntheticNames = Set(methodPlan.syntheticParams.map(\.name))
        // syntheticParams / implWrapper：转发 Impl 声明形参（可能与 public 增参列表不同）。
        if !methodName.hasSuffix("Impl"),
           methodPlan.wrapStyle == .syntheticParams || methodPlan.wrapStyle == .implWrapper,
           let implName = KoRegroupMethodPairing.implCompanionName(for: methodName)
        {
            if let implMethod = classPlan.methods.first(where: { $0.method.name == implName }) {
                return callArgs(from: implMethod.method.params)
            }
            let forward = methodPlan.method.params.filter { !syntheticNames.contains($0.name) }
            return callArgs(from: forward)
        }
        if KoRegroupMethodPairing.implCompanionName(for: methodName) != nil {
            let implParams = methodPlan.method.params.filter { spec in
                guard !spec.isClosure, !syntheticNames.contains(spec.name) else { return false }
                return spec.label == "_" || spec.label == spec.name
            }
            if !implParams.isEmpty {
                return callArgs(from: implParams)
            }
            if let implName = KoRegroupMethodPairing.implCompanionName(for: methodName),
               let implMethod = classPlan.methods.first(where: { $0.method.name == implName })
            {
                return callArgs(from: implMethod.method.params)
            }
        }
        if let route = regroupPlan.methodRouting[lookupName] {
            let routed = routedCallArgs(methodPlan: methodPlan, route: route)
            let destRegular = methodPlan.method.params.filter { !$0.isClosure && !syntheticNames.contains($0.name) }
            let routedSlots = routed.filter { $0 == "," }.count + 1
            if !destRegular.isEmpty, routedSlots > destRegular.count {
                return callArgs(from: destRegular)
            }
            return routed
        }
        let params = methodPlan.method.params.filter { !syntheticNames.contains($0.name) }
        return callArgs(from: params)
    }

    /// 路由到其它 KoR 类型时，按目标方法完整签名生成实参（可见参数用形参名，其余用默认值）。
    private static func routedCallArgs(methodPlan: KoRegroupMethodPlan, route: KoRegroupMethodRoute) -> String {
        let visible = Set(methodPlan.method.params.map(\.name))
        let regular: [KoParamSpec]
        if route.wrapStyle == .syntheticParams, !route.syntheticParams.isEmpty {
            regular = KoParamCallArgumentBuilder.mergedPublicParams(
                originalParams: route.originalParams,
                syntheticParams: route.syntheticParams
            )
        } else {
            regular = route.originalParams.filter { !$0.isClosure }
        }
        let closures = route.originalParams.filter(\.isClosure)
        let facadeClosures = methodPlan.method.params.filter(\.isClosure)
        let parts = (regular + closures).map { spec -> String in
            if spec.isClosure {
                if visible.contains(spec.name) {
                    return formatRoutedArg(spec, expression: spec.name)
                }
                if let local = facadeClosures.first {
                    return formatRoutedArg(spec, expression: local.name)
                }
                return formatRoutedArg(spec, expression: "{ _ in }")
            }
            if visible.contains(spec.name) {
                return formatRoutedArg(spec, expression: spec.name)
            }
            if KoParamLiteralDefaults.isDictionaryType(spec.typeText) {
                for candidate in KoParamCallArgumentBuilder.dictionaryArgumentNames where visible.contains(candidate) {
                    return formatRoutedArg(spec, expression: candidate)
                }
            }
            let literal = routedLiteral(for: spec)
            return formatRoutedArg(spec, expression: literal)
        }
        return parts.joined(separator: ", ")
    }

    private static func formatRoutedArg(_ spec: KoParamSpec, expression: String) -> String {
        if spec.isUnlabeled || spec.label == "_" { return expression }
        return "\(spec.label): \(expression)"
    }

    private static func routedLiteral(for spec: KoParamSpec) -> String {
        return KoStorageCallLiteralPolicy.generatedLiteral(for: spec)
    }

    private static func indent(_ text: String, level: Int) -> String {
        let pad = String(repeating: " ", count: level * 4)
        let normalized = normalizeRelativeIndent(text)
        return normalized.split(separator: "\n", omittingEmptySubsequences: false)
            .map { line -> String in
                let content = String(line)
                if content.trimmingCharacters(in: .whitespaces).isEmpty { return "" }
                return pad + content
            }
            .joined(separator: "\n")
    }

    private static func normalizeRelativeIndent(_ text: String) -> String {
        let lines = text.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        var depth = 0
        var result: [String] = []
        for (index, line) in lines.enumerated() {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            if trimmed.isEmpty {
                result.append("")
                continue
            }
            if trimmed.hasPrefix("}") {
                depth = max(0, depth - 1)
            }
            var lineDepth = depth
            if index > 0 {
                let previous = lines[index - 1].trimmingCharacters(in: .whitespaces)
                if previous.hasSuffix(",") {
                    lineDepth = depth + 1
                }
            }
            result.append(String(repeating: " ", count: lineDepth * 4) + trimmed)
            if opensBlock(trimmed) {
                depth += 1
            }
        }
        return result.joined(separator: "\n")
    }

    private static func opensBlock(_ line: String) -> Bool {
        if line.hasSuffix("{") { return true }
        if line.contains("{"), line.hasSuffix("in") { return true }
        return false
    }

    private static func typeOpeningInherits(for plan: KoRegroupClassPlan) -> String {
        switch plan.typeKind {
        case .class:
            return inheritanceClause(for: plan)
        case .struct, .enum:
            guard !plan.protocols.isEmpty else { return "" }
            return ": " + plan.protocols.joined(separator: ", ")
        }
    }

    private static func inheritanceClause(for plan: KoRegroupClassPlan) -> String {
        var parts: [String] = []
        if let superclass = plan.superclass {
            parts.append(superclass)
        } else if plan.needsObjCRuntime {
            parts.append("NSObject")
        }
        parts.append(contentsOf: plan.protocols)
        guard !parts.isEmpty else { return "" }
        return ": " + parts.joined(separator: ", ")
    }
}

enum KoRegroupHostFacadeBuilder {
    private static func callArgExpression(for spec: KoParamSpec) -> String {
        if spec.isInout { return "&\(spec.name)" }
        return spec.name
    }

    static func publicSignature(for plan: KoRegroupMethodPlan) -> String {
        let method = plan.method
        let regular = method.params.filter { !$0.isClosure }
        let closures = method.params.filter(\.isClosure)
        var merged = regular
        for item in plan.syntheticParams {
            merged.append(item)
        }
        let all = merged + closures
        let paramText = formatParams(all)
        let ret = method.returnTypeText.map { " -> \($0)" } ?? ""
        if paramText.isEmpty { return "\(method.name)()\(ret)" }
        return "\(method.name)(\(paramText))\(ret)"
    }

    /// 与 `publicSignature(for:)` 使用同一套形参（method + synthetic + closure），避免 route 子集走字面量漏传 `body` 等。
    private static func publicFacadeParams(for plan: KoRegroupMethodPlan) -> [KoParamSpec] {
        let regular = plan.method.params.filter { !$0.isClosure }
        var merged = regular
        for item in plan.syntheticParams {
            if !merged.contains(where: { $0.name == item.name }) {
                merged.append(item)
            }
        }
        return merged + plan.method.params.filter(\.isClosure)
    }

    static func callArgs(
        for plan: KoRegroupMethodPlan,
        classPlan: KoRegroupClassPlan,
        route: KoRegroupMethodRoute? = nil
    ) -> String {
        _ = classPlan
        _ = route
        return callArgs(from: publicFacadeParams(for: plan))
    }

    static func callArgs(fromDeclarationParams params: [KoParamSpec]) -> String {
        callArgs(from: params)
    }

    /// Host facade 转发到 holder：与 facade 同签名的转发直接用 facade 形参名（避免 route 仅含 Impl 子集时漏传 `body` 等）。
    private static func routedFacadeCallArgs(
        methodPlan: KoRegroupMethodPlan,
        route: KoRegroupMethodRoute,
        facadeParams: [KoParamSpec]
    ) -> String {
        if !facadeParams.isEmpty {
            return callArgs(from: facadeParams)
        }
        var visible = Set(facadeParams.map(\.name))
        let facadeByLabel = Dictionary(
            facadeParams.filter { $0.label != "_" && $0.label != $0.name }.map { ($0.label, $0.name) },
            uniquingKeysWith: { first, _ in first }
        )
        let regular: [KoParamSpec]
        if route.wrapStyle == .syntheticParams, !route.syntheticParams.isEmpty {
            regular = KoParamCallArgumentBuilder.mergedPublicParams(
                originalParams: route.originalParams,
                syntheticParams: route.syntheticParams
            )
        } else {
            regular = route.originalParams.filter { !$0.isClosure }
        }
        let closures = route.originalParams.filter(\.isClosure)
        let facadeClosures = facadeParams.filter(\.isClosure)
        let parts = (regular + closures).map { spec -> String in
            if spec.isClosure {
                if visible.contains(spec.name) {
                    return formatFacadeArg(spec, expression: spec.name)
                }
                if let local = facadeClosures.first {
                    return formatFacadeArg(spec, expression: local.name)
                }
                return formatFacadeArg(spec, expression: "{ _ in }")
            }
            if visible.contains(spec.name) {
                return formatFacadeArg(spec, expression: spec.name)
            }
            if KoParamLiteralDefaults.isDictionaryType(spec.typeText) {
                for candidate in KoParamCallArgumentBuilder.dictionaryArgumentNames where visible.contains(candidate) {
                    return formatFacadeArg(spec, expression: candidate)
                }
            }
            if let local = facadeByLabel[spec.label] {
                return formatFacadeArg(spec, expression: local)
            }
            let literal = routedLiteral(for: spec)
            return formatFacadeArg(spec, expression: literal)
        }
        return parts.joined(separator: ", ")
    }

    private static func routedLiteral(for spec: KoParamSpec) -> String {
        if spec.isClosure {
            return "{ _ in }"
        }
        return KoStorageCallLiteralPolicy.generatedLiteral(for: spec)
    }

    private static func formatFacadeArg(_ spec: KoParamSpec, expression: String) -> String {
        if spec.isUnlabeled || spec.label == "_" { return expression }
        return "\(spec.label): \(expression)"
    }

    private static func formatParams(_ params: [KoParamSpec]) -> String {
        params.map { spec in
            let defaultVal = spec.signatureDefaultSuffix
            if spec.label == "_" {
                return "_ \(spec.name): \(spec.typeText)\(defaultVal)"
            }
            if spec.label == spec.name {
                return "\(spec.name): \(spec.typeText)\(defaultVal)"
            }
            return "\(spec.label) \(spec.name): \(spec.typeText)\(defaultVal)"
        }.joined(separator: ", ")
    }

    private static func callArgs(from params: [KoParamSpec]) -> String {
        params.map { spec in
            let expr = callArgExpression(for: spec)
            if spec.isTrailingClosureParam {
                return "\(spec.label): \(expr)"
            }
            if spec.isUnlabeled || spec.label == "_" { return expr }
            return "\(spec.label): \(expr)"
        }.joined(separator: ", ")
    }

    /// 从 `func ko_foo(_ body: Any, completion: @escaping (Bool) -> Void)` 推导转发实参（尊重嵌套泛型/闭包类型中的逗号）。
    static func callArgsFromSignature(_ signature: String) -> String {
        KoSignatureParamParser.callArgsFromSignature(signature)
    }
}
