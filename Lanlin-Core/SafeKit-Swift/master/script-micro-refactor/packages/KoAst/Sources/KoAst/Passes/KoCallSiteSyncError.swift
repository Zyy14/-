import Foundation

enum KoCallSiteSyncError: Error, CustomStringConvertible {
    case unmappedArguments([KoArgumentMapper.Failure])

    var description: String {
        switch self {
        case .unmappedArguments(let failures):
            let lines = failures.prefix(12).map { "  \($0.methodName).\($0.paramName): \($0.reason)" }
            return "sync-calls: \(failures.count) unmapped argument(s)\n" + lines.joined(separator: "\n")
        }
    }
}
