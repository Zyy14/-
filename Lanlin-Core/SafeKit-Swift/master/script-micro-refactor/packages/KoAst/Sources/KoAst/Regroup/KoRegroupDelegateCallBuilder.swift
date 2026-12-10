import Foundation

/// Builds delegate → logic `ko_*` call suffixes from live signatures or routing.
enum KoRegroupDelegateCallBuilder {
    static func callSuffix(
        for delegate: KoRegroupDelegateMethodPlan,
        logicMethod: String,
        route: KoRegroupMethodRoute?,
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) -> String {
        if let plan = callSiteCatalog.planForGeneratedCall(methodName: logicMethod, preferStatic: false) {
            return callSuffix(for: delegate, plan: plan)
        }

        guard let route else {
            return legacySuffix(for: delegate)
        }

        let publicParams: [KoParamSpec]
        if route.wrapStyle == .syntheticParams, !route.syntheticParams.isEmpty {
            publicParams = KoParamCallArgumentBuilder.mergedPublicParams(
                originalParams: route.originalParams,
                syntheticParams: route.syntheticParams
            )
        } else {
            publicParams = route.originalParams
        }

        return callSuffix(for: delegate, params: publicParams)
    }

    static func callSuffix(for delegate: KoRegroupDelegateMethodPlan, plan: KoParamTransformPlan) -> String {
        callSuffix(for: delegate, params: plan.params)
    }

    private static func callSuffix(for delegate: KoRegroupDelegateMethodPlan, params: [KoParamSpec]) -> String {
        let bindings = delegateBindings(for: delegate)
        var parts: [String] = []
        for spec in params where !spec.isClosure {
            if let bound = resolvedDelegateBinding(for: spec, bindings: bindings) {
                parts.append(formatArg(spec, expression: bound))
            } else if let literal = spec.defaultValue, !literal.isEmpty {
                parts.append(formatArg(spec, expression: literal))
            } else {
                if let literal = KoParamLiteralDefaults.literal(forTypeText: spec.typeText) {
                    parts.append(formatArg(spec, expression: literal))
                }
            }
        }
        if parts.isEmpty { return legacySuffix(for: delegate) }
        return "(\(parts.joined(separator: ", ")))"
    }

    private static func resolvedDelegateBinding(
        for spec: KoParamSpec,
        bindings: [String: String]
    ) -> String? {
        var keys: [String] = [spec.name, spec.label]
        if spec.typeText.contains("SKPaymentQueue") {
            keys.append("queue")
        }
        if spec.typeText.contains("SKPaymentTransaction") {
            keys.append(contentsOf: ["transactions", "log", "source"])
        }
        var seen = Set<String>()
        for key in keys where key != "_" && seen.insert(key).inserted {
            guard let raw = bindings[key] else { continue }
            let expr = KoParamSyntaxFactory.parseExpr(raw)
            if KoParamCallArgumentBuilder.acceptsCallArgument(expr, for: spec) {
                return raw
            }
        }
        return nil
    }

    private static func delegateBindings(for delegate: KoRegroupDelegateMethodPlan) -> [String: String] {
        switch delegate.methodName {
        case "gestureRecognizerShouldBegin":
            return ["gestureRecognizer": "gestureRecognizer"]
        case "paymentQueue":
            return [
                "queue": "queue",
                "transactions": "transactions",
            ]
        case "productsRequest":
            return ["request": "request", "response": "response"]
        case "adjustAttributionChanged":
            return ["attribution": "attribution"]
        case "webView":
            return ["webView": "webView", "offset": "webView"]
        case "webViewWebContentProcessDidTerminate":
            return ["webView": "webView", "offset": "webView"]
        case "userContentController":
            return ["message": "message", "meta": "message"]
        default:
            return [:]
        }
    }

    private static func formatArg(_ spec: KoParamSpec, expression: String) -> String {
        if spec.isUnlabeled || spec.label == "_" {
            return expression
        }
        return "\(spec.label): \(expression)"
    }

    private static func legacySuffix(for delegate: KoRegroupDelegateMethodPlan) -> String {
        switch delegate.methodName {
        case "gestureRecognizerShouldBegin": return "(gestureRecognizer)"
        case "paymentQueue": return "(transactions)"
        case "productsRequest": return "(request, response: response)"
        case "adjustAttributionChanged": return "(attribution)"
        case "webView": return "(webView)"
        case "webViewWebContentProcessDidTerminate": return "(webView)"
        case "userContentController": return "(message)"
        default: return "()"
        }
    }
}
