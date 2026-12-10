import Foundation

enum KoSkipRuleLoader {
    static func loadDefault() throws -> KoSkipRules {
        guard let url = Bundle.module.url(forResource: "skip_rules", withExtension: "json") else {
            return KoSkipRules(
                skipMethodPrefixes: ["ko_selector_"],
                skipIfAttributes: ["objc", "objcMembers"],
                skipIfModifiers: ["override"],
                skipProtocolRequirements: true,
                skipSelectorExpressions: true,
                protectedFiles: ["KoDelegates.swift"]
            )
        }
        return try load(from: url)
    }

    static func load(from url: URL) throws -> KoSkipRules {
        let data = try Data(contentsOf: url)
        let json = try JSONSerialization.jsonObject(with: data) as? [String: Any] ?? [:]

        return KoSkipRules(
            skipMethodPrefixes: json["skip_method_prefixes"] as? [String] ?? [],
            skipIfAttributes: Set(json["skip_if_attributes"] as? [String] ?? []),
            skipIfModifiers: Set(json["skip_if_modifiers"] as? [String] ?? []),
            skipProtocolRequirements: json["skip_protocol_requirements"] as? Bool ?? true,
            skipSelectorExpressions: json["skip_selector_expressions"] as? Bool ?? true,
            protectedFiles: Set(json["protected_files"] as? [String] ?? [])
        )
    }
}
