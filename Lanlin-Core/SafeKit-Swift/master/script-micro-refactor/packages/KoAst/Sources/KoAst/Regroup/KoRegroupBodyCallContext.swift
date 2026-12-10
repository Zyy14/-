import Foundation

/// 搬迁方法体 AST 改调用时的上下文（替代 `KoRegroupBodyRewriter` 文本 replaceSelf/BareCalls）。
struct KoRegroupBodyCallContext {
    let currentMethodName: String
    let classPlan: KoRegroupClassPlan
    let routing: [String: KoRegroupMethodRoute]
    let anchorMethods: Set<String>
    let regroupPlan: KoRegroupPlan
    let sameClassMethods: Set<String>
    let koSetKeyTypes: [String: String]
    let callSiteCatalog: KoCallSitePlanCatalog

    init(
        methodName: String,
        classPlan: KoRegroupClassPlan,
        routing: [String: KoRegroupMethodRoute],
        anchorMethods: Set<String>,
        regroupPlan: KoRegroupPlan,
        koSetKeyTypes: [String: String]? = nil,
        callSiteCatalog: KoCallSitePlanCatalog = .empty
    ) {
        let nestedClassPlan = regroupPlan.classes.first { candidate in
            candidate.hostContainer?.className == classPlan.className
                && candidate.methods.contains(where: { $0.method.name == methodName })
        }
        let routedClassName = routing[methodName]?.className
        let routedClassPlan = routedClassName.flatMap { className in
            regroupPlan.classes.first(where: { $0.className == className })
        }
        let effectiveClassPlan = nestedClassPlan ?? routedClassPlan ?? classPlan
        self.currentMethodName = methodName
        self.classPlan = effectiveClassPlan
        self.routing = routing
        self.anchorMethods = anchorMethods
        self.regroupPlan = regroupPlan
        self.callSiteCatalog = callSiteCatalog
        self.sameClassMethods = Set(effectiveClassPlan.methods.map(\.method.name))
        if let koSetKeyTypes {
            self.koSetKeyTypes = koSetKeyTypes
        } else {
            let corpus = effectiveClassPlan.methods.map {
                $0.method.bodyText + "\n" + $0.method.sourceText
            }.joined(separator: "\n")
            self.koSetKeyTypes = KoRegroupKoSetClosureTypeIndex.build(from: corpus)
        }
    }

    /// 返回调用前缀（不含方法名）。约定 ko_* 全局唯一：同类调 self/类名，否则 routing[method].accessPath。
    func calleePrefix(for method: String) -> String? {
        guard method != currentMethodName, method.hasPrefix("ko_"), !method.hasSuffix("Impl") else { return nil }
        if regroupPlan.objcMethodRouting[method] != nil { return nil }

        if sameClassMethods.contains(method) {
            switch classPlan.form {
            case .staticMethods:
                return classPlan.className
            case .singleton, .instance:
                return "self"
            }
        }

        if let kernelPrefix = kernelStorageCalleePrefix(for: method) {
            return kernelPrefix
        }
        return routing[method]?.accessPath
    }

    /// 裸调用 qualify。
    func bareAnchorCalleePrefix(for method: String) -> String? {
        guard method.hasPrefix("ko_"), !method.hasSuffix("Impl") else { return nil }
        if regroupPlan.objcMethodRouting[method] != nil { return nil }
        if let kernelPrefix = kernelStorageAccessPrefix(for: method) {
            return kernelPrefix
        }
        return routing[method]?.accessPath
    }

    /// 从 KoKernel extension 迁出的方法体内，storage API 应走 host 的 kernel 属性；
    /// 不参与「ko_* 全局唯一 → routing[method].accessPath」裸调路由（见 `KoRegroupRoutingCatalog`）。
    func kernelStorageCalleePrefix(for method: String) -> String? {
        guard KoStorageCallLiteralPolicy.isStorageSyncMethod(method) else { return nil }
        switch classPlan.form {
        case .singleton, .instance:
            return "self.\(classPlan.koKernelPropertyName)"
        case .staticMethods:
            return nil
        }
    }

    private func kernelStorageAccessPrefix(for method: String) -> String? {
        guard KoStorageCallLiteralPolicy.isStorageSyncMethod(method) else { return nil }
        switch classPlan.form {
        case .singleton, .instance:
            return classPlan.koKernelPropertyName
        case .staticMethods:
            return nil
        }
    }
}
