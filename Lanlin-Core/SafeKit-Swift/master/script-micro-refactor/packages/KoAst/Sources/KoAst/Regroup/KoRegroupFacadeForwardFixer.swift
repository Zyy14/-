import Foundation

/// Facade 单行 `return holder.foo()` 偶发丢失 `}`，以及连带多余 `}`。
enum KoRegroupFacadeForwardFixer {
    static func repair(_ text: String) -> String {
        var result = text
        if let regex = try? NSRegularExpression(
            pattern: #"^(        return .+\n)(    func )"#,
            options: [.anchorsMatchLines]
        ) {
            let range = NSRange(result.startIndex..., in: result)
            result = regex.stringByReplacingMatches(
                in: result,
                options: [],
                range: range,
                withTemplate: "$1    }\n$2"
            )
        }
        return result
    }
}
