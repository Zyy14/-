import Foundation

enum KoRegroupWrapNaming {
    static func wrapperName(for methodName: String) -> String {
        methodName + "New"
    }
}
