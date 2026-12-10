import Foundation

/// Resolves KoKernel / layer-2 host holder access paths without the invalid `ko_holder` placeholder.
enum KoRegroupHolderAccess {
    /// Access prefix for a layer-2 host type (facade / routing entry).
    static func hostAccessPrefix(for host: KoRegroupHostContext) -> String {
        switch host.form {
        case .singleton:
            return "\(host.className).\(host.singletonName ?? "ko_shared")"
        case .staticMethods:
            return host.className
        case .instance:
            if let holder = host.kernelHolderName {
                return "KoKernel.ko_shared.\(holder)"
            }
            return "KoKernel.ko_shared"
        }
    }

    /// Access path for a nested holder property on `host` (layer-2 sub-class).
    static func nestedHolderAccessPath(host: KoRegroupHostContext, holder: String) -> String {
        switch host.form {
        case .singleton:
            let singleton = host.singletonName ?? "ko_shared"
            return "\(host.className).\(singleton).\(holder)"
        case .staticMethods:
            return "\(host.className).\(holder)"
        case .instance:
            if let kernelHolder = host.kernelHolderName {
                return "KoKernel.ko_shared.\(kernelHolder).\(holder)"
            }
            return "KoKernel.ko_shared.\(holder)"
        }
    }

    /// Property name for a nested holder on a host, derived from the regroup class name (`KoRABC_1` → `ko_abc_1`).
    static func holderPropertyName(forClassName className: String) -> String {
        "ko_" + className.replacingOccurrences(of: "KoR", with: "").lowercased()
    }

    /// Holder property on a class plan: explicit `koKernelHolderName`, or inferred from host linkage.
    static func resolvedHolderPropertyName(for cls: KoRegroupClassPlan) -> String? {
        if let holder = cls.koKernelHolderName { return holder }
        if cls.hostContainer != nil {
            return holderPropertyName(forClassName: cls.className)
        }
        return nil
    }

    /// Routing access path for methods declared on `cls`.
    static func methodAccessPath(for cls: KoRegroupClassPlan) -> String {
        if cls.visibility == .internal, let host = cls.hostContainer {
            if let holder = resolvedHolderPropertyName(for: cls) {
                return nestedHolderAccessPath(host: host, holder: holder)
            }
            return hostAccessPrefix(for: host)
        }
        switch cls.form {
        case .singleton:
            return "\(cls.className).\(cls.koSingletonName)"
        case .staticMethods:
            return cls.className
        case .instance:
            guard let holder = resolvedHolderPropertyName(for: cls) else { return cls.className }
            if let host = cls.hostContainer {
                return nestedHolderAccessPath(host: host, holder: holder)
            }
            return "KoKernel.ko_shared.\(holder)"
        }
    }

    /// Static regroup body rewrite: host property chain for methods on a staticMethods class.
    static func staticHostAccess(for host: KoRegroupHostContext, kernelProperty: String) -> String {
        switch host.form {
        case .singleton:
            let singleton = host.singletonName ?? "ko_shared"
            return "\(host.className).\(singleton).\(kernelProperty)"
        case .instance:
            if let holder = host.kernelHolderName {
                return "KoKernel.ko_shared.\(holder).\(kernelProperty)"
            }
            return "KoKernel.ko_shared.\(kernelProperty)"
        case .staticMethods:
            return host.className
        }
    }
}
