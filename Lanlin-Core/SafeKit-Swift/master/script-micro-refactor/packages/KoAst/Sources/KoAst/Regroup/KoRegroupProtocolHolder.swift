import Foundation
import SwiftSyntax

/// L1 instance holders on `KoKernel`：随机部分用协议类型声明，init 仍赋具体类。
enum KoRegroupProtocolHolder {
    static func protocolName(for className: String) -> String { "\(className)Protocol" }

    static func apply(to classes: inout [KoRegroupClassPlan], layer: Int, rng: inout KoSeededRNG) {
        guard layer == 1 else { return }
        let cfg = KoAstConfig.shared.transformRegroup.protocolHolder
        let pool = classes.indices.filter { classes[$0].isProtocolHolderEligible }
        guard !pool.isEmpty else { return }

        let count = pickCount(from: pool.count, cfg: cfg, rng: &rng)
        for index in rng.shuffled(pool).prefix(count) {
            let cls = classes[index]
            let proto = protocolName(for: cls.className)
            var protocols = cls.protocols
            if !protocols.contains(proto) { protocols.append(proto) }
            classes[index] = KoRegroupClassPlan(
                index: cls.index,
                className: cls.className,
                fileName: cls.fileName,
                typeKind: cls.typeKind,
                form: cls.form,
                koSingletonName: cls.koSingletonName,
                koKernelPropertyName: cls.koKernelPropertyName,
                initParamName: cls.initParamName,
                koKernelHolderName: cls.koKernelHolderName,
                hostContainer: cls.hostContainer,
                visibility: cls.visibility,
                superclass: cls.superclass,
                protocols: protocols,
                holderProtocolName: proto,
                methods: cls.methods,
                imports: cls.imports
            )
        }
    }

    static func finalize(in directory: URL, plans: [KoRegroupPlan]) throws {
        let l1Classes = plans.first(where: { $0.layer == 1 })?.classes ?? []
        let l2Classes = plans.first(where: { $0.layer == 2 })?.classes ?? []
        let allClasses = l1Classes + l2Classes
        guard !allClasses.isEmpty else { return }

        for plan in l1Classes where plan.holderProtocolName != nil {
            let url = directory.appendingPathComponent(plan.fileName)
            guard FileManager.default.fileExists(atPath: url.path) else { continue }
            var source = try String(contentsOf: url, encoding: .utf8)
            let refreshed = refreshProtocol(in: source, plan: plan, allClasses: allClasses)
            if refreshed != source {
                try refreshed.write(to: url, atomically: true, encoding: .utf8)
            }
        }
    }

    static func protocolLines(
        for plan: KoRegroupClassPlan,
        allClasses: [KoRegroupClassPlan] = [],
        source: String? = nil,
        hostFacadePatch: KoRegroupHostFacadePatch? = nil,
        containerPatch: KoRegroupContainerPatch? = nil
    ) -> [String]? {
        guard let proto = plan.holderProtocolName else { return nil }
        let declared = source.map { declaredMethodNames(in: $0, typeName: plan.className) }
        let classPool = allClasses.isEmpty ? [plan] : allClasses
        var lines = ["protocol \(proto) {"]
        var seenProperties = Set<String>()
        var seenMethods = Set<String>()

        for (holder, typeName) in nestedHolderRequirements(l1: plan, allClasses: classPool) {
            guard seenProperties.insert(holder).inserted else { continue }
            lines.append("    var \(holder): \(typeName)! { get }")
        }

        if let patch = containerPatch {
            for item in patch.holderAssignments {
                guard !item.holder.contains(".") else { continue }
                let propName = propertyName(fromHolder: item.holder)
                guard seenProperties.insert(propName).inserted else { continue }
                lines.append("    \(protocolPropertyRequirement(for: item))")
            }
        }

        for methodPlan in plan.methods where publishes(methodPlan, in: plan) {
            let name = methodPlan.method.name
            if let declared, !declared.contains(name) { continue }
            guard seenMethods.insert(name).inserted else { continue }
            for attr in methodPlan.method.availabilityAttributes {
                lines.append("    \(attr)")
            }
            if methodPlan.method.availabilityAttributes.isEmpty,
               let guardVersion = KoAvailabilitySupport.inferredAvailabilityGuard(
                   bodyText: methodPlan.method.bodyText,
                   availabilityAttributes: []
               )
            {
                lines.append("    @available(\(guardVersion), *)")
            }
            lines.append("    func \(protocolRequirement(for: methodPlan))")
        }

        if let patch = hostFacadePatch {
            for facade in patch.methods {
                let name = methodName(fromSignature: facade.signature)
                guard seenMethods.insert(name).inserted else { continue }
                lines.append("    func \(stripDefaultArguments(facade.signature))")
            }
        }

        guard !seenProperties.isEmpty || !seenMethods.isEmpty else { return nil }
        lines.append("}")
        return lines
    }

    /// finalize：把 L2 facade / nested holder 补进已生成的 protocol 块。
      static func syncProtocolBlock(
        source: String,
        plan: KoRegroupClassPlan,
        allClasses: [KoRegroupClassPlan] = [],
        hostFacadePatch: KoRegroupHostFacadePatch?,
        containerPatch: KoRegroupContainerPatch? = nil
    ) -> String {
        guard let proto = plan.holderProtocolName,
              let lines = protocolLines(
                  for: plan,
                  allClasses: allClasses,
                  source: source,
                  hostFacadePatch: hostFacadePatch,
                  containerPatch: containerPatch
              )
        else { return source }
        let block = lines.joined(separator: "\n")
        let marker = "protocol \(proto)"
        guard let start = source.range(of: marker) else { return source }
        guard let open = source[start.lowerBound...].firstIndex(of: "{"),
              let close = findMatchingCloseBrace(in: source, open: open)
        else { return source }
        let end = source.index(after: close)
        var result = source
        result.replaceSubrange(start.lowerBound..<end, with: block)
        return mergeImportsForProtocolBlock(result, block: block)
    }

    /// protocol holder：`ko_host.ko_nested.ko_method` 收成 `ko_host.ko_method`（走 L1 facade）。
    static func syncHolderChainCalls(
        source: String,
        hostFacadePatches: [KoRegroupHostFacadePatch],
        kernelHolderByClass: [String: String],
        protocolTypedKernelHolders: Set<String> = [],
        hostSourcesByClassName: [String: String] = [:]
    ) -> String {
        guard !hostFacadePatches.isEmpty else { return source }
        var result = source
        for patch in hostFacadePatches {
            guard let kernelHolder = kernelHolderByClass[patch.hostClassName] else { continue }
            if protocolTypedKernelHolders.contains(kernelHolder) { continue }
            let prefix = "KoKernel.ko_shared.\(kernelHolder)"
            for facade in patch.methods {
                let methodName = String(facade.signature.prefix(while: { $0 != "(" }))
                guard hostDeclaresFacadeMethod(
                    hostSource: hostSourcesByClassName[patch.hostClassName],
                    hostClassName: patch.hostClassName,
                    methodName: methodName
                ) else { continue }
                let long = "\(prefix).\(facade.holderName).\(methodName)"
                let short = "\(prefix).\(methodName)"
                result = result.replacingOccurrences(of: long, with: short)
            }
        }
        return result
    }

    /// L2 host 上已有 facade 转发时才允许把 `ko_host.ko_nested.ko_x` 收成 `ko_host.ko_x`。
    static func hostDeclaresFacadeMethod(
        hostSource: String?,
        hostClassName: String,
        methodName: String
    ) -> Bool {
        guard let hostSource else { return false }
        guard let block = KoRegroupTypeBlockExtractor.block(source: hostSource, typeName: hostClassName) else {
            return false
        }
        let escaped = NSRegularExpression.escapedPattern(for: methodName)
        let pattern = "\\bfunc\\s+\(escaped)\\s*\\("
        return block.range(of: pattern, options: .regularExpression) != nil
    }

    static func kernelHolderMap(from patches: [KoRegroupContainerPatch]) -> [String: String] {
        var map: [String: String] = [:]
        for patch in patches where patch.containerClassName == "KoKernel" {
            for item in patch.holderAssignments where !item.holder.contains(".") {
                map[item.className] = item.holder
            }
        }
        return map
    }

    /// KoKernel holders declared as `*Protocol` cannot receive facade-shortened call paths.
    static func protocolTypedKernelHolders(from patches: [KoRegroupContainerPatch]) -> Set<String> {
        var holders = Set<String>()
        for patch in patches where patch.containerClassName == "KoKernel" {
            for item in patch.holderAssignments where item.propertyType.hasSuffix("Protocol") {
                holders.insert(item.holder)
            }
        }
        return holders
    }

    static func refreshProtocol(
        in source: String,
        plan: KoRegroupClassPlan,
        allClasses: [KoRegroupClassPlan]
    ) -> String {
        guard let proto = plan.holderProtocolName,
              let lines = protocolLines(for: plan, allClasses: allClasses, source: source)
        else { return source }
        let block = lines.joined(separator: "\n")
        if let range = protocolBlockRange(in: source, name: proto) {
            return source.replacingCharacters(in: range, with: block)
        }
        if let insertAt = typeDeclLineRange(in: source, typeName: plan.className)?.lowerBound {
            return source[..<insertAt] + block + "\n\n" + source[insertAt...]
        }
        return source
    }

    static func nestedHolderRequirements(
        l1: KoRegroupClassPlan,
        allClasses: [KoRegroupClassPlan]
    ) -> [(holder: String, typeName: String)] {
        allClasses.compactMap { nested in
            guard nested.hostContainer?.className == l1.className,
                  let holder = nested.koKernelHolderName
            else { return nil }
            return (holder, nested.className)
        }
        .sorted { $0.holder < $1.holder }
    }

    static func declaredMethodNames(in source: String, typeName: String) -> Set<String> {
        let file = KoSourceFile(
            url: URL(fileURLWithPath: "\(typeName).swift"),
            relativePath: "\(typeName).swift",
            text: source
        )
        let tree = KoSyntaxParser.parse(file: file)
        var names = Set<String>()
        for statement in tree.statements {
            collectMethodNames(in: statement.item, typeName: typeName, activeType: nil, into: &names)
        }
        return names
    }

    static func publishes(_ plan: KoRegroupMethodPlan, in classPlan: KoRegroupClassPlan) -> Bool {
        let name = plan.method.name
        guard name.hasSuffix("Impl") else { return true }
        let wrapper = String(name.dropLast(4))
        return !classPlan.methods.contains { $0.method.name == wrapper }
    }

    static func protocolRequirement(for plan: KoRegroupMethodPlan) -> String {
        let raw: String
        switch plan.wrapStyle {
        case .direct, .newWrapper:
            raw = KoRegroupGenerator.declarationSignature(for: plan)
        case .syntheticParams, .implWrapper:
            raw = KoRegroupHostFacadeBuilder.publicSignature(for: plan)
        }
        return stripDefaultArguments(raw)
    }

    private static func collectMethodNames(
        in item: CodeBlockItemSyntax.Item,
        typeName: String,
        activeType: String?,
        into names: inout Set<String>
    ) {
        switch item {
        case .decl(let decl):
            collectMethodNames(in: decl, typeName: typeName, activeType: activeType, into: &names)
        default:
            break
        }
    }

    private static func collectMethodNames(
        in decl: DeclSyntax,
        typeName: String,
        activeType: String?,
        into names: inout Set<String>
    ) {
        if let cls = decl.as(ClassDeclSyntax.self) {
            let next = cls.name.text == typeName ? typeName : activeType
            for member in cls.memberBlock.members {
                collectMethodNames(in: member.decl, typeName: typeName, activeType: next, into: &names)
            }
            return
        }
        if let st = decl.as(StructDeclSyntax.self) {
            let next = st.name.text == typeName ? typeName : activeType
            for member in st.memberBlock.members {
                collectMethodNames(in: member.decl, typeName: typeName, activeType: next, into: &names)
            }
            return
        }
        if let en = decl.as(EnumDeclSyntax.self) {
            let next = en.name.text == typeName ? typeName : activeType
            for member in en.memberBlock.members {
                collectMethodNames(in: member.decl, typeName: typeName, activeType: next, into: &names)
            }
            return
        }
        if activeType == typeName, let fn = decl.as(FunctionDeclSyntax.self) {
            let name = fn.name.text
            if name.hasPrefix("ko_") { names.insert(name) }
        }
    }

    private static func methodName(fromSignature signature: String) -> String {
        String(signature.prefix(while: { $0 != "(" }))
    }

    private static func propertyName(fromHolder holder: String) -> String {
        holder.hasPrefix("static ") ? String(holder.dropFirst(7)) : holder
    }

    private static func mergeImportsForProtocolBlock(_ source: String, block: String) -> String {
        let tokens = Set(
            block.split { !$0.isLetter && !$0.isNumber && $0 != "_" }.map(String.init)
        )
        let imports = KoRegroupImportMap.imports(for: tokens)
        guard !imports.isEmpty else { return source }
        return KoRegroupFileMerger.mergeImports(into: source, imports: Array(imports).sorted())
    }

    private static func stripDefaultArguments(_ signature: String) -> String {
        guard let regex = try? NSRegularExpression(
            pattern: #" = (?:"(?:\\.|[^"])*"|'(?:\\.|[^'])*'|[^,)]+)"#
        ) else { return signature }
        let range = NSRange(signature.startIndex..., in: signature)
        return regex.stringByReplacingMatches(in: signature, range: range, withTemplate: "")
    }

    private static func protocolBlockRange(in source: String, name: String) -> Range<String.Index>? {
        guard let start = source.range(of: "protocol \(name) {") else { return nil }
        var index = start.upperBound
        var depth = 1
        while index < source.endIndex {
            let ch = source[index]
            if ch == "{" { depth += 1 }
            if ch == "}" {
                depth -= 1
                if depth == 0 {
                    return start.lowerBound..<source.index(after: index)
                }
            }
            index = source.index(after: index)
        }
        return nil
    }

    private static func typeDeclLineRange(in source: String, typeName: String) -> Range<String.Index>? {
        let prefixes = ["final class \(typeName)", "class \(typeName)", "struct \(typeName)", "enum \(typeName)"]
        for prefix in prefixes {
            if let range = source.range(of: prefix) {
                return range
            }
        }
        return nil
    }

    private static func protocolPropertyRequirement(for item: KoRegroupHolderAssignment) -> String {
        let isStatic = item.holder.hasPrefix("static ")
        let propName = isStatic ? String(item.holder.dropFirst(7)) : item.holder
        let typeName = item.propertyType
        if isStatic {
            return "static var \(propName): \(typeName)! { get }"
        }
        return "var \(propName): \(typeName)! { get }"
    }

    private static func findMatchingCloseBrace(in source: String, open: String.Index) -> String.Index? {
        KoRegroupTypeBlockExtractor.findMatchingCloseBrace(in: source, open: open)
    }

    private static func pickCount(from poolSize: Int, cfg: KoAstRegroupProtocolHolderConfig, rng: inout KoSeededRNG) -> Int {
        guard poolSize > 0 else { return 0 }
        let minP = max(1, (poolSize * cfg.minSelectPercent + 99) / 100)
        let maxP = max(minP, (poolSize * cfg.maxSelectPercent) / 100)
        if minP >= maxP { return minP }
        return minP + rng.nextInt(upperBound: maxP - minP + 1)
    }
}
