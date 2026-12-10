import Foundation

struct KoSkipRules {
    let skipMethodPrefixes: [String]
    let skipIfAttributes: Set<String>
    let skipIfModifiers: Set<String>
    let skipProtocolRequirements: Bool
    let skipSelectorExpressions: Bool
    let protectedFiles: Set<String>

    func shouldSkipMethod(
        file: String,
        name: String,
        attributes: [String],
        modifiers: [String],
        inExtension: Bool
    ) -> (skipped: Bool, reason: String?) {
        if protectedFiles.contains(where: { file.hasSuffix($0) }) {
            return (true, "protected_file")
        }

        for prefix in skipMethodPrefixes where name.hasPrefix(prefix) {
            return (true, "prefix:\(prefix)")
        }

        for attr in attributes where skipIfAttributes.contains(attr) {
            return (true, "attribute:\(attr)")
        }

        for modifier in modifiers where skipIfModifiers.contains(modifier) {
            return (true, "modifier:\(modifier)")
        }

        if skipProtocolRequirements, inExtension, looksLikeProtocolRequirement(name: name, modifiers: modifiers) {
            return (true, "protocol_requirement")
        }

        return (false, nil)
    }

    private func looksLikeProtocolRequirement(name: String, modifiers: [String]) -> Bool {
        if modifiers.contains("override") { return true }
        let protocolLikePrefixes = [
            "webView", "paymentQueue", "productsRequest", "adjustAttribution",
            "userContentController", "gestureRecognizer",
        ]
        return protocolLikePrefixes.contains { name.hasPrefix($0) }
    }
}
