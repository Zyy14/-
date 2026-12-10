import Foundation

/// Where a nested holder receives its `KoKernel` reference.
/// Centralizes init-time vs runtime singleton access so regroup cannot silently emit deadlocks.
enum KoRegroupKernelRef: Equatable {
    /// `KoKernel.ko_shared` — only valid in lazy singleton properties or ordinary method bodies.
    case shared
    /// `self` inside `KoKernel.override init()`.
    case initReceiver
    /// Parameter of `init(_: KoKernel)` on an instance host, e.g. `value` in `init(value: KoKernel)`.
    case initParam(String)

    var swiftExpression: String {
        switch self {
        case .shared:
            return "KoKernel.ko_shared"
        case .initReceiver:
            return "self"
        case .initParam(let name):
            return name
        }
    }

    /// True when referencing the singleton during an init body would re-enter `dispatch_once`.
    var isUnsafeInInitBody: Bool {
        if case .shared = self { return true }
        return false
    }
}

enum KoRegroupHolderAssignmentKind {
    /// Holder property assigned inside `KoKernel.override init()`.
    case kernelDirectInit
    /// Holder property assigned inside `init(_: KoKernel)` on an instance host.
    case nestedInInstanceInit(KoRegroupHostContext)
    /// `lazy var` on a singleton host — evaluated after the singleton exists.
    case singletonLazyProperty
}

enum KoRegroupKernelBridge {
    static func kernelRef(for kind: KoRegroupHolderAssignmentKind) -> KoRegroupKernelRef {
        switch kind {
        case .kernelDirectInit:
            return .initReceiver
        case .nestedInInstanceInit(let host):
            guard host.form == .instance, let name = host.kernelInitParamName, !name.isEmpty else {
                return .initParam("/* regroup: missing KoKernel init param for \(host.className) */")
            }
            return .initParam(name)
        case .singletonLazyProperty:
            return .shared
        }
    }

    static func kernelRefForNestedHolder(on host: KoRegroupHostContext) -> KoRegroupKernelRef {
        switch host.form {
        case .instance:
            return kernelRef(for: .nestedInInstanceInit(host))
        case .singleton, .staticMethods:
            return kernelRef(for: .singletonLazyProperty)
        }
    }

    static func kernelRef(
        containerClassName: String,
        host: KoRegroupHostContext?,
        lazyProperty: Bool
    ) -> KoRegroupKernelRef {
        if lazyProperty {
            return .shared
        }
        if containerClassName == "KoKernel" {
            return .initReceiver
        }
        if let host {
            return kernelRef(for: .nestedInInstanceInit(host))
        }
        return .initReceiver
    }
}

struct KoRegroupHolderAssignment: Equatable {
    let holder: String
    let className: String
    let propertyType: String
    let initParam: String
    let kernelRef: KoRegroupKernelRef

    var initArg: String { kernelRef.swiftExpression }

    init(
        holder: String,
        className: String,
        propertyType: String? = nil,
        initParam: String,
        kernelRef: KoRegroupKernelRef
    ) {
        self.holder = holder
        self.className = className
        self.propertyType = propertyType ?? className
        self.initParam = initParam
        self.kernelRef = kernelRef
    }
}

struct KoRegroupInitSafetyViolation: CustomStringConvertible {
    let fileName: String
    let context: String
    let message: String

    var description: String {
        "\(fileName): \(context): \(message)"
    }
}

enum KoRegroupInitSafetyError: Error, CustomStringConvertible {
    case violations([KoRegroupInitSafetyViolation])
    case missingKernelInitParam(hostClass: String, holderClass: String)

    var description: String {
        switch self {
        case .violations(let items):
            return "regroup init safety check failed:\n" + items.map(\.description).joined(separator: "\n")
        case .missingKernelInitParam(let host, let holder):
            return "regroup planner error: missing init(_: KoKernel) parameter name for host \(host) while assigning nested holder \(holder)"
        }
    }
}

enum KoRegroupInitSafetyValidator {
    private static let kernelInitSignature = #"init\s*\(\s*(\w+)\s*:\s*KoKernel\s*\)"#
    private static let kernelOverrideInit = "override init()"

    static func validate(patches: [KoRegroupContainerPatch]) throws {
        for patch in patches {
            for assignment in patch.holderAssignments {
                if case .initParam(let name) = assignment.kernelRef,
                   name.contains("missing KoKernel init param") {
                    throw KoRegroupInitSafetyError.missingKernelInitParam(
                        hostClass: patch.containerClassName,
                        holderClass: assignment.className
                    )
                }
            }
        }
    }

    static func validate(directory: URL) throws {
        let urls = try FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        )
        .filter { $0.pathExtension == "swift" }

        var violations: [KoRegroupInitSafetyViolation] = []
        for url in urls {
            let source = try String(contentsOf: url, encoding: .utf8)
            violations.append(contentsOf: validate(source: source, fileName: url.lastPathComponent))
        }
        guard violations.isEmpty else {
            throw KoRegroupInitSafetyError.violations(violations)
        }
    }

    static func validate(source: String, fileName: String) -> [KoRegroupInitSafetyViolation] {
        var violations: [KoRegroupInitSafetyViolation] = []

        if let bodyRange = kernelOverrideInitBodyRange(in: source) {
            let body = String(source[bodyRange])
            if body.contains("KoKernel.ko_shared") {
                violations.append(
                    KoRegroupInitSafetyViolation(
                        fileName: fileName,
                        context: "KoKernel.override init()",
                        message: "must not reference KoKernel.ko_shared during singleton initialization"
                    )
                )
            }
        }

        var searchStart = source.startIndex
        while let match = source[searchStart...].range(
            of: kernelInitSignature,
            options: .regularExpression
        ) {
            let signature = String(source[match])
            let paramName = captureInitParam(from: signature) ?? "?"
            guard let openBrace = source[match.upperBound...].firstIndex(of: "{"),
                  let closeBrace = KoRegroupKernelPatcher.findMatchingCloseBracePublic(
                    in: source,
                    open: openBrace,
                    searchStart: match.upperBound
                  )
            else {
                searchStart = match.upperBound
                continue
            }
            let body = String(source[source.index(after: openBrace)..<closeBrace])
            if body.contains("KoKernel.ko_shared") {
                violations.append(
                    KoRegroupInitSafetyViolation(
                        fileName: fileName,
                        context: signature.trimmingCharacters(in: .whitespacesAndNewlines),
                        message: "must use init parameter `\(paramName)` instead of KoKernel.ko_shared"
                    )
                )
            }
            searchStart = closeBrace
        }

        return violations
    }

    private static func kernelOverrideInitBodyRange(in source: String) -> Range<String.Index>? {
        guard let initRange = source.range(of: kernelOverrideInit) else { return nil }
        let tail = source[initRange.upperBound...]
        guard let openBrace = tail.firstIndex(of: "{"),
              let closeBrace = KoRegroupKernelPatcher.findMatchingCloseBracePublic(
                in: source,
                open: openBrace,
                searchStart: initRange.upperBound
              )
        else { return nil }
        return source.index(after: openBrace)..<closeBrace
    }

    private static func captureInitParam(from signature: String) -> String? {
        guard let regex = try? NSRegularExpression(pattern: kernelInitSignature) else { return nil }
        let range = NSRange(signature.startIndex..., in: signature)
        guard let match = regex.firstMatch(in: signature, options: [], range: range),
              match.numberOfRanges > 1,
              let swiftRange = Range(match.range(at: 1), in: signature)
        else { return nil }
        return String(signature[swiftRange])
    }
}

extension KoRegroupHostContext {
    func enriched(kernelInitParamMap: [String: String]) -> KoRegroupHostContext {
        guard form == .instance, kernelInitParamName == nil,
              let param = kernelInitParamMap[className]
        else { return self }
        return KoRegroupHostContext(
            className: className,
            fileName: fileName,
            form: form,
            singletonName: singletonName,
            kernelHolderName: kernelHolderName,
            kernelPropertyName: kernelPropertyName,
            kernelInitParamName: param
        )
    }
}
