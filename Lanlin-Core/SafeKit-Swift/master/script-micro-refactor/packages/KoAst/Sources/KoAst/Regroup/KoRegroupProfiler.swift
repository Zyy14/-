import Foundation

enum KoRegroupProfiler {
    static let enabled = ProcessInfo.processInfo.environment["KO_AST_PROFILE"] == "1"

    private static var start = CFAbsoluteTimeGetCurrent()
    private static var last = CFAbsoluteTimeGetCurrent()
    private static var totals: [String: Double] = [:]

    static func reset() {
        start = CFAbsoluteTimeGetCurrent()
        last = start
        totals = [:]
    }

    static func lap(_ name: String) {
        guard enabled else { return }
        let now = CFAbsoluteTimeGetCurrent()
        totals[name, default: 0] += now - last
        last = now
    }

    static func report() {
        guard enabled else { return }
        let total = CFAbsoluteTimeGetCurrent() - start
        fputs("\n=== KoAst regroup profile ===\n", stderr)
        for (name, seconds) in totals.sorted(by: { $0.value > $1.value }) {
            let pct = total > 0 ? seconds / total * 100 : 0
            fputs(String(format: "  %6.2fs (%5.1f%%)  %@\n", seconds, pct, name), stderr)
        }
        fputs(String(format: "  %6.2fs (100.0%%)  total\n", total), stderr)
    }
}
