import Foundation

/// 历史文本补丁入口（已停用；调用点同步统一走 `KoCallSiteReplacementApplier` AST 改写）。
enum KoCallSiteTextFallback {
    static func apply(to source: String) -> String {
        source
    }

    private static func replaceAll(_ text: String, _ target: String, _ replacement: String) -> String {
        text.replacingOccurrences(of: target, with: replacement)
    }

    private static func patchLoginHandleResponse(_ text: String) -> String {
        guard let regex = try? NSRegularExpression(
            pattern: #"\.ko_loginHandleResponse\(\s*([^,]+?)\s*,\s*(?:isAuto|thread):\s*(true|false)\s*\)"#
        ) else { return text }
        let ns = NSRange(text.startIndex..., in: text)
        return regex.stringByReplacingMatches(
            in: text,
            range: ns,
            withTemplate: ".ko_loginHandleResponse(title: 0, amount: 0, thread: $2, ratio: $1)"
        )
    }

    private static func patchWebEval(_ text: String) -> String {
        var result = text
        let pattern = #"KoR80C_0\.ko_webEval\((?!pair:)"#
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return result }
        let range = NSRange(result.startIndex..., in: result)
        result = regex.stringByReplacingMatches(
            in: result,
            range: range,
            withTemplate: "KoR80C_0.ko_webEval(pair: "
        )
        result = result.replacingOccurrences(
            of: "KoR80C_0.ko_webEval(pair: vc, sql: true,",
            with: "KoR80C_0.ko_webEval(pair: vc, sql: false,"
        )
        if let re = try? NSRegularExpression(
            pattern: #"KoR80C_0\.ko_webEval\(pair: ([^,]+), sql: (true|false), "#
        ) {
            let ns = NSRange(result.startIndex..., in: result)
            result = re.stringByReplacingMatches(
                in: result,
                range: ns,
                withTemplate: "KoR80C_0.ko_webEval(pair: $1, sql: $2, "
            )
        }
        if let re = try? NSRegularExpression(
            pattern: #"KoR80C_0\.ko_webEval\(pair: ([^,]+), ([^,]+), completion: nil\)"#
        ) {
            let ns = NSRange(result.startIndex..., in: result)
            result = re.stringByReplacingMatches(
                in: result,
                range: ns,
                withTemplate: "KoR80C_0.ko_webEval(pair: $1, sql: false, $2, completion: nil)"
            )
        }
        return result
    }

    private static func patchIapLog(_ text: String) -> String {
        text.replacingOccurrences(
            of: ".ko_iapLog(order, fallback:",
            with: ".ko_iapLog(callback: order, detail: 3, handle:"
        )
    }

    private static func patchOrderLogMode(_ text: String) -> String {
        guard let regex = try? NSRegularExpression(
            pattern: #"\.ko_orderLog\(owner: \"7B\", storage: ([^)]+)\) \{"#
        ) else { return text }
        let ns = NSRange(text.startIndex..., in: text)
        return regex.stringByReplacingMatches(
            in: text,
            range: ns,
            withTemplate: ".ko_orderLog(owner: \"7B\", storage: $1, mode: false) {"
        )
    }

    private static func patchJsEscapeCall(_ text: String) -> String {
        guard let regex = try? NSRegularExpression(
            pattern: #"\.ko_jsEscape\((?!rule:)([A-Za-z0-9_.]+(?:\([^)]*\))?)\)"#
        ) else { return text }
        let ns = NSRange(text.startIndex..., in: text)
        return regex.stringByReplacingMatches(
            in: text,
            range: ns,
            withTemplate: ".ko_jsEscape(rule: $1, map: 0, nonce: \"\", path: 0)"
        )
    }

    private static func patchMakeHost(_ text: String) -> String {
        guard let regex = try? NSRegularExpression(
            pattern: #"\.ko_makeHost\(scene: ([^,]+), bg: ([^)]+)\)"#
        ) else { return text }
        let ns = NSRange(text.startIndex..., in: text)
        return regex.stringByReplacingMatches(
            in: text,
            range: ns,
            withTemplate: ".ko_makeHost(scene: $1, bg: $2, count: 0.0, trigger: \"00\")"
        )
    }

    private static func patchNetworkMonitor(_ text: String) -> String {
        guard let regex = try? NSRegularExpression(
            pattern: #"\.ko_networkMonitor\(once: (true|false)\) \{ "#
        ) else { return text }
        let ns = NSRange(text.startIndex..., in: text)
        return regex.stringByReplacingMatches(
            in: text,
            range: ns,
            withTemplate: ".ko_networkMonitor(once: $1, metric: \"7B\", input: 0.5) { "
        )
    }

    private static func patchShowNetworkAlert(_ text: String) -> String {
        text.replacingOccurrences(
            of: ".ko_showNetworkAlert()",
            with: ".ko_showNetworkAlert(request: 1, resource: true, memory: 5.9)"
        )
    }

    private static func patchSecureContainer(_ text: String) -> String {
        text.replacingOccurrences(
            of: ".ko_secureContainer()",
            with: ".ko_secureContainer(endpoint: 0.5, floatValue: 2)"
        )
    }
}
