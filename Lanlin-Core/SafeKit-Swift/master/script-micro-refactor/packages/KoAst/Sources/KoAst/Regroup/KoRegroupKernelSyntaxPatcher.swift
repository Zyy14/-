import Foundation

/// P2：`KoRegroupKernelPatcher` 的 AST 路径（holder 插入仍复用文本生成后 parse）。
enum KoRegroupKernelSyntaxPatcher {
    static func patch(source: String, plan: KoRegroupPlan) -> String {
        var text = source
        var insertProps: [String] = []
        var insertInits: [String] = []

        for cls in plan.classes where cls.form == .instance {
            guard let holder = cls.koKernelHolderName else { continue }
            let propType = cls.holderProtocolName ?? cls.className
            let propLine = "    var \(holder): \(propType)!"
            if !text.contains(propLine) { insertProps.append(propLine) }
            let initLine = "        \(holder) = \(cls.className)(\(cls.initParamName): self)"
            if !text.contains(initLine) { insertInits.append(initLine) }
        }
        for delegate in plan.delegateClasses {
            let propLine = "    var \(delegate.koKernelHolderName): \(delegate.className)!"
            if !text.contains(propLine) { insertProps.append(propLine) }
            let initLine = "        \(delegate.koKernelHolderName) = \(delegate.className)(\(delegate.initParamName): self)"
            if !text.contains(initLine) { insertInits.append(initLine) }
        }

        if !insertProps.isEmpty || !insertInits.isEmpty {
            text = KoRegroupContainerSyntaxPatcher.insertKoKernelHolders(
                source: text,
                propLines: insertProps,
                initLines: insertInits
            )
        }
        return finalizeKernelInit(source: text, plan: plan)
    }

    static func finalizeKernelInit(source: String, plan: KoRegroupPlan) -> String {
        var text = KoRegroupKernelInitSyntaxRewriter.rewrite(source: source, plan: plan)
        text = KoRegroupKernelBootstrapStripRewriter.strip(from: text)
        return text
    }

    static func rewriteKernelInitCalls(source: String, plan: KoRegroupPlan) -> String {
        KoRegroupKernelInitSyntaxRewriter.rewrite(source: source, plan: plan)
    }

    static func ensureBootstrapInLoginRoot(
        source: String,
        routing: [String: KoRegroupMethodRoute]
    ) -> String {
        KoRegroupBootstrapSyntaxApplier.apply(source: source, routing: routing)
    }
}
