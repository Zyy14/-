import Foundation

enum KoParamUseTemplateLoader {
    static let insertBeginMarker = "// 自动插入代码开始  新增参数插入"
    static let insertEndMarker = "// 自动插入代码结束"
    /// Pick use-statements for ONE synthetic param in a method (caller selects the param).
    static func lines(
        methodName: String,
        type: KoBasicParamType,
        paramName: String,
        koReceiver: String = "",
        usage: inout KoParamUseTemplateUsage,
        rng: inout KoSeededRNG
    ) -> [String] {
        usage.pickLines(
            methodName: methodName,
            type: type,
            paramName: paramName,
            koReceiver: koReceiver,
            rng: &rng
        )
    }

    /// Assign use-statements to at most one synthetic param per method.
    static func assignOneSyntheticUse(
        methodName: String,
        params: inout [KoParamSpec],
        usage: inout KoParamUseTemplateUsage,
        insertProbabilityPercent: Int,
        koReceiver: String = "",
        rng: inout KoSeededRNG
    ) {
        guard !usage.isFullyExhausted else { return }
        let eligible = params.indices.filter { index in
            guard params[index].isSynthetic,
                  let kind = KoBasicParamType(typeText: params[index].typeText) else { return false }
            return usage.hasAvailableTemplate(for: kind)
        }
        guard !eligible.isEmpty else { return }
        guard rng.chance(insertProbabilityPercent) else { return }
        let index = eligible[rng.nextInt(upperBound: eligible.count)]
        let param = params[index]
        guard let kind = KoBasicParamType(typeText: param.typeText) else { return }
        let useLines = lines(
            methodName: methodName,
            type: kind,
            paramName: param.name,
            koReceiver: koReceiver,
            usage: &usage,
            rng: &rng
        )
        guard !useLines.isEmpty else { return }
        params[index] = KoParamSpec(
            label: param.label,
            name: param.name,
            typeText: param.typeText,
            defaultValue: param.defaultValue,
            isSynthetic: param.isSynthetic,
            isClosure: param.isClosure,
            isInout: param.isInout,
            useStatements: useLines
        )
    }

    static func consumeLines(for params: [KoParamSpec]) -> [String] {
        params.filter(\.isSynthetic).flatMap(\.useStatements)
    }

    static func wrappedInsertLines(for params: [KoParamSpec]) -> [String] {
        let lines = consumeLines(for: params)
        guard !lines.isEmpty else { return [] }
        return [insertBeginMarker] + lines + [insertEndMarker]
    }

    static func previewCatalog() -> String {
        KoParamUseTemplateRepository.previewText()
    }
}
