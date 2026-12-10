import Foundation
import SwiftSyntax

/// 平台版本敏感代码统一用 `if #available` 包裹（不用方法级 `@available`）。
enum KoAvailabilitySupport {
    static func availabilityAttributes(from attributes: AttributeListSyntax) -> [String] {
        attributes.compactMap { element -> String? in
            guard case let .attribute(attr) = element else { return nil }
            let text = attr.trimmedDescription
            guard text.hasPrefix("@available") else { return nil }
            return text
        }
    }

    /// 用于 `#available(iOS 14.0, *)` 的平台版本文本，如 `iOS 14.0`。
    static func inferredAvailabilityGuard(bodyText: String, availabilityAttributes: [String]) -> String? {
        resolvedGuardVersion(bodyText: bodyText, availabilityAttributes: availabilityAttributes)
    }

    /// regroup / void-merge：方法体或分支尚未含 `#available` 时，整段包一层 guard。
    static func wrapMethodBodyIfNeeded(
        body: String,
        availabilityAttributes: [String],
        returnTypeText: String? = nil
    ) -> String {
        guard let guardVersion = resolvedGuardVersion(
            bodyText: body,
            availabilityAttributes: availabilityAttributes
        ) else { return body }
        if body.contains("#available(") {
            return appendFallbackElseIfNeeded(body: body, returnTypeText: returnTypeText)
        }
        let wrapped = wrapMethodBody(body, guardVersion: guardVersion)
        guard let fallback = unavailableFallbackReturn(returnTypeText: returnTypeText) else {
            return wrapped
        }
        return wrapped + " else {\n    return \(fallback)\n}"
    }

    static func wrapIndentedStatements(
        _ statements: [String],
        guardVersion: String,
        baseIndent: String
    ) -> [String] {
        guard !statements.isEmpty else {
            return ["\(baseIndent)if #available(\(guardVersion), *) {}"]
        }
        let wrapped = wrapMethodBody(
            statements.joined(separator: "\n"),
            guardVersion: guardVersion,
            baseIndent: baseIndent
        )
        return wrapped.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
    }

    static func wrapMethodBody(
        _ body: String,
        guardVersion: String,
        baseIndent: String = ""
    ) -> String {
        let trimmed = body.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            return "\(baseIndent)if #available(\(guardVersion), *) {}"
        }
        let innerIndent = baseIndent + "    "
        let lines = trimmed.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        let sourceBase = minimumLeadingIndent(in: lines)
        var result = ["\(baseIndent)if #available(\(guardVersion), *) {"]
        for line in lines {
            let text = String(line)
            let stripped = text.trimmingCharacters(in: .whitespaces)
            if stripped.isEmpty { continue }
            let relative = max(0, leadingSpaceCount(text) - sourceBase)
            result.append(innerIndent + String(repeating: " ", count: relative) + stripped)
        }
        result.append("\(baseIndent)}")
        return result.joined(separator: "\n")
    }

    /// `#available` 包裹后旧系统无返回值路径时，为可选/标量返回类型补 fallback。
    private static func unavailableFallbackReturn(returnTypeText: String?) -> String? {
        guard let raw = returnTypeText?.trimmingCharacters(in: .whitespacesAndNewlines), !raw.isEmpty else {
            return nil
        }
        if raw.hasSuffix("?") {
            return "nil as \(raw)"
        }
        let stripped = raw.replacingOccurrences(of: "?", with: "")
        if stripped.contains("UInt") || stripped.contains("Int") {
            return "0"
        }
        if stripped.contains("Double") || stripped.contains("CGFloat") || stripped.contains("Float") {
            return "0"
        }
        if stripped.contains("Bool") {
            return "false"
        }
        if stripped == "String" {
            return "\"\""
        }
        return nil
    }

    /// 已有 `#available` 且无 `else` 时，为标量/可选返回类型补旧系统 fallback。
    static func appendFallbackElseIfNeeded(body: String, returnTypeText: String?) -> String {
        guard body.contains("#available("),
              !body.contains(" else {"),
              let fallback = unavailableFallbackReturn(returnTypeText: returnTypeText)
        else { return body }

        let trimmed = body.trimmingCharacters(in: .whitespacesAndNewlines)
        guard trimmed.hasSuffix("}") else { return body }
        return trimmed + " else {\n    return \(fallback)\n}"
    }

    private static func resolvedGuardVersion(bodyText: String, availabilityAttributes: [String]) -> String? {
        if bodyText.contains("#available(") {
            return nil
        }
        if let parsed = parsePlatformVersion(from: availabilityAttributes) {
            return parsed
        }
        return inferredPlatformVersion(fromBody: bodyText)
    }

    private static func parsePlatformVersion(from attributes: [String]) -> String? {
        for attr in attributes {
            if let version = firstMatch(in: attr, pattern: #"iOS\s+(\d+(?:\.\d+)?)"#) {
                return "iOS \(version)"
            }
        }
        return nil
    }

    private static func inferredPlatformVersion(fromBody body: String) -> String? {
        let ios15Markers = [
            "requestMediaCapturePermissionFor",
            "WKPermissionDecision",
        ]
        if ios15Markers.contains(where: { body.contains($0) }) {
            return "iOS 15.0"
        }
        let ios14Markers = [
            "requestReview(in:",
            "allowsContentJavaScript",
            "defaultWebpagePreferences",
            "WKWebpagePreferences()",
        ]
        if ios14Markers.contains(where: { body.contains($0) }) {
            return "iOS 14.0"
        }
        return nil
    }

    private static func minimumLeadingIndent(in lines: [String]) -> Int {
        lines.enumerated()
            .compactMap { idx, line -> Int? in
                let stripped = line.trimmingCharacters(in: .whitespaces)
                guard !stripped.isEmpty, !stripped.hasPrefix("//") else { return nil }
                return leadingSpaceCount(line)
            }
            .min() ?? 0
    }

    private static func leadingSpaceCount(_ line: String) -> Int {
        line.prefix(while: { $0 == " " }).count
    }

    private static func firstMatch(in text: String, pattern: String) -> String? {
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return nil }
        let range = NSRange(text.startIndex..<text.endIndex, in: text)
        guard let match = regex.firstMatch(in: text, range: range),
              match.numberOfRanges > 1,
              let swiftRange = Range(match.range(at: 1), in: text)
        else { return nil }
        return String(text[swiftRange])
    }
}

private extension SyntaxProtocol {
    var trimmedDescription: String {
        description.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
