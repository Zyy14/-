import Foundation

/// params 分步：wrap → rename → augment → shuffle；`full` 为旧版一步全做。
enum KoParamTransformPhase: String, CaseIterable, Equatable {
    case wrap
    case rename
    case augment
    case shuffle
    case full

    init?(cliValue: String?) {
        guard let raw = cliValue?.trimmingCharacters(in: .whitespacesAndNewlines).lowercased(),
              !raw.isEmpty
        else {
            self = .full
            return
        }
        guard let phase = KoParamTransformPhase(rawValue: raw) else { return nil }
        self = phase
    }
}
