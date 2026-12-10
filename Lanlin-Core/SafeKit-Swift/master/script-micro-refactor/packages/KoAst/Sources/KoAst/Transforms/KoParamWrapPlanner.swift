import Foundation
import SwiftSyntax

enum KoParamWrapKind: String, CaseIterable, Equatable {
    case tuple
    case array
    case dictionary
}

struct KoParamWrapPlan: Equatable {
    let kind: KoParamWrapKind
    let wrappedParam: KoParamSpec
    let sourceParams: [KoParamSpec]
    let unwrapStatements: [String]
    let closureParams: [KoParamSpec]

    var publicParams: [KoParamSpec] {
        [wrappedParam] + closureParams
    }
}

enum KoParamWrapPlanner {
    /// 包装参数内部名（无 `_` / `ko` 前缀）；优先 `bundle`。
    private static let bundleInternalNameCandidates = ["bundle", "payload", "group", "tuple"]
    private static let legacyBundleInternalNames: Set<String> = ["_koBundle"]

    /// 已做参数包装：首参为 bundle 容器（tuple / [Any] / [String: Any]）。
    static func isWrappedBundleParameter(_ spec: KoParamSpec) -> Bool {
        guard !spec.isClosure else { return false }
        let known = Set(bundleInternalNameCandidates).union(legacyBundleInternalNames)
        guard known.contains(spec.name) else { return false }
        return isWrapContainerType(spec.typeText)
    }

    static func build(
        regularParams: [KoParamSpec],
        closureParams: [KoParamSpec],
        forbiddenNames: Set<String> = [],
        rng: inout KoSeededRNG
    ) -> KoParamWrapPlan? {
        guard regularParams.count >= 2 else { return nil }
        let kind = KoParamWrapKind.allCases[rng.nextInt(upperBound: KoParamWrapKind.allCases.count)]

        let donor = regularParams[rng.nextInt(upperBound: regularParams.count)]
        let wrapName = pickBundleInternalName(forbidden: forbiddenNames, rng: &rng)
        let wrapLabel = wrapLabel(reusing: donor, from: regularParams, rng: &rng)
        let typeText = wrappedTypeText(kind: kind, params: regularParams)

        let wrapped = KoParamSpec(
            label: wrapLabel,
            name: wrapName,
            typeText: typeText,
            defaultValue: nil,
            isSynthetic: false,
            isClosure: false,
            isInout: false,
            useStatements: []
        )

        let unwrap = makeUnwrapStatements(
            kind: kind,
            wrapName: wrapName,
            sourceParams: regularParams,
            rng: &rng
        )

        return KoParamWrapPlan(
            kind: kind,
            wrappedParam: wrapped,
            sourceParams: regularParams,
            unwrapStatements: unwrap,
            closureParams: closureParams
        )
    }

    static func wrapCallExpression(
        bindings: [String: ExprSyntax],
        sourceParams: [KoParamSpec],
        kind: KoParamWrapKind
    ) -> ExprSyntax? {
        let exprs: [ExprSyntax] = sourceParams.compactMap { bindings[$0.name] }
        guard exprs.count == sourceParams.count else { return nil }

        switch kind {
        case .tuple:
            let inner = exprs.map(\.trimmedDescription).joined(separator: ", ")
            return KoParamSyntaxFactory.parseExpr("(\(inner))")
        case .array:
            let inner = exprs.map(\.trimmedDescription).joined(separator: ", ")
            return KoParamSyntaxFactory.parseExpr("[\(inner)]")
        case .dictionary:
            let pairs = zip(sourceParams, exprs).map { param, expr in
                let key = param.isUnlabeled ? param.name : param.label
                return "\"\(key)\": \(expr.trimmedDescription)"
            }
            return KoParamSyntaxFactory.parseExpr("[\(pairs.joined(separator: ", "))]")
        }
    }

    // MARK: - Private

    private static func pickBundleInternalName(forbidden: Set<String>, rng: inout KoSeededRNG) -> String {
        for candidate in bundleInternalNameCandidates where !forbidden.contains(candidate) {
            return candidate
        }
        var used = Set<String>()
        return KoParamNamePool.pickInternalName(used: &used, forbidden: forbidden, rng: &rng)
    }

    private static func wrapLabel(
        reusing donor: KoParamSpec,
        from regularParams: [KoParamSpec],
        rng: inout KoSeededRNG
    ) -> String {
        if !donor.isUnlabeled, KoParamNamePool.isAllowedParameterLabel(donor.label) {
            return donor.label
        }
        let labeled = regularParams.filter {
            !$0.isUnlabeled && KoParamNamePool.isAllowedParameterLabel($0.label)
        }
        if !labeled.isEmpty {
            return labeled[rng.nextInt(upperBound: labeled.count)].label
        }
        if KoParamNamePool.isAllowedParameterLabel(donor.name) {
            return donor.name
        }
        var used = Set<String>()
        let forbidden = Set(
            regularParams.flatMap { spec in
                [spec.name, spec.label].filter { $0 != "_" }
            }
        )
        return KoParamNamePool.pickLabel(used: &used, forbidden: forbidden, rng: &rng)
    }

    private static func isWrapContainerType(_ typeText: String) -> Bool {
        let t = typeText.trimmingCharacters(in: .whitespacesAndNewlines)
        if t.hasPrefix("("), t.hasSuffix(")") { return true }
        if t == "[Any]" { return true }
        if t.hasPrefix("[String:") { return true }
        return false
    }

    private static func wrappedTypeText(kind: KoParamWrapKind, params: [KoParamSpec]) -> String {
        switch kind {
        case .tuple:
            return "(" + params.map(\.typeText).joined(separator: ", ") + ")"
        case .array:
            return "[Any]"
        case .dictionary:
            return "[String: Any]"
        }
    }

    private static func makeUnwrapStatements(
        kind: KoParamWrapKind,
        wrapName: String,
        sourceParams: [KoParamSpec],
        rng: inout KoSeededRNG
    ) -> [String] {
        let lines: [String]
        switch kind {
        case .tuple:
            lines = sourceParams.enumerated().map { index, param in
                let rhs = "\(wrapName).\(index)" + typedUnwrapSuffix(typeText: param.typeText, rng: &rng)
                return "let \(param.name) = \(rhs)"
            }
        case .array:
            lines = sourceParams.enumerated().map { index, param in
                let rhs = "\(wrapName)[\(index)]" + typedUnwrapSuffix(typeText: param.typeText, rng: &rng)
                return "let \(param.name) = \(rhs)"
            }
        case .dictionary:
            lines = sourceParams.map { param in
                let key = param.isUnlabeled ? param.name : param.label
                let rhs = "\(wrapName)[\"\(key)\"]" + typedUnwrapSuffix(typeText: param.typeText, rng: &rng)
                return "let \(param.name) = \(rhs)"
            }
        }
        return rng.shuffled(lines)
    }

    /// 解包必须落到具体类型，避免 `Any?` 导致调用点编译失败。
    private static func typedUnwrapSuffix(typeText: String, rng: inout KoSeededRNG) -> String {
        if rng.chance(45) {
            let fallback = defaultLiteral(for: typeText)
            return " as? \(typeText) ?? \(fallback)"
        }
        return " as! \(typeText)"
    }

    private static func defaultLiteral(for typeText: String) -> String {
        let base = typeText.hasSuffix("?") ? String(typeText.dropLast()) : typeText
        switch base {
        case "Bool": return "false"
        case "String": return "\"\""
        case "CGFloat", "Double", "Float": return "0"
        case "UInt": return "0"
        default: return "0"
        }
    }
}

private extension ExprSyntax {
    var trimmedDescription: String {
        description.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
