import Foundation

enum KoSeedParser {
    /// Current local time formatted as `2026-05-29-18-53`.
    static func currentDateTimeSeedText(date: Date = Date()) -> String {
        let calendar = Calendar.current
        let parts = calendar.dateComponents([.year, .month, .day, .hour, .minute], from: date)
        guard
            let year = parts.year,
            let month = parts.month,
            let day = parts.day,
            let hour = parts.hour,
            let minute = parts.minute
        else {
            return "1970-01-01-00-00"
        }
        return String(format: "%04d-%02d-%02d-%02d-%02d", year, month, day, hour, minute)
    }

    /// Resolves seed from CLI `--seed`, or `KO_AST_SEED` when the flag is omitted.
    /// Omitted / `random` / `auto` → cryptographically varied UInt64 each run (label `random-XXXXXXXX`).
    static func resolve(_ text: String?) -> (label: String, value: UInt64) {
        let fromEnv = ProcessInfo.processInfo.environment["KO_AST_SEED"]
        let raw = (text ?? fromEnv)?.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let raw, !raw.isEmpty else {
            return randomSeed()
        }
        let lowered = raw.lowercased()
        if lowered == "random" || lowered == "auto" {
            return randomSeed()
        }
        if lowered == "time" || lowered == "now" {
            let label = currentDateTimeSeedText()
            return (label, parse(label))
        }
        return (raw, parse(raw))
    }

    /// One-off random seed; label is printed in the transform report for `--seed <label>` replay.
    static func randomSeed() -> (label: String, value: UInt64) {
        var value = UInt64.random(in: 1...UInt64.max)
        if value == 0 {
            value = 0x9E37_79B9_7F4A_7C15
        }
        let label = String(format: "random-%08X", UInt32(truncatingIfNeeded: value))
        return (label, value)
    }

    /// Parses `--seed` value.
    /// - Numeric: `42`
    /// - Date-time: `2026-05-29-18-53` or `2026-05-29-18:53`
    /// - Other strings: stable FNV-1a hash
    static func parse(_ text: String) -> UInt64 {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return 42 }

        if let value = UInt64(trimmed) {
            return value
        }

        if let dateSeed = parseDateTimeSeed(trimmed) {
            return dateSeed
        }

        return fnv1a64(trimmed)
    }

    private static func parseDateTimeSeed(_ text: String) -> UInt64? {
        let normalized = text.replacingOccurrences(of: ":", with: "-")
        let parts = normalized.split(separator: "-", omittingEmptySubsequences: false).map(String.init)
        guard parts.count == 5,
              let year = UInt64(parts[0]), parts[0].count == 4,
              let month = UInt64(parts[1]), parts[1].count == 2,
              let day = UInt64(parts[2]), parts[2].count == 2,
              let hour = UInt64(parts[3]), parts[3].count == 2,
              let minute = UInt64(parts[4]), parts[4].count == 2,
              (1...12).contains(month),
              (1...31).contains(day),
              hour <= 23,
              minute <= 59
        else {
            return nil
        }

        return year &* 1_000_000_000
            &+ month &* 10_000_000
            &+ day &* 100_000
            &+ hour &* 1_000
            &+ minute
    }

    private static func fnv1a64(_ text: String) -> UInt64 {
        var hash: UInt64 = 0xCBF2_9CE4_8422_2325
        for byte in text.utf8 {
            hash ^= UInt64(byte)
            hash &*= 0x0000_0100_0000_01B3
        }
        return hash == 0 ? 0x9E37_79B9_7F4A_7C15 : hash
    }
}
