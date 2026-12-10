import Foundation

/// regroup 分步：`restructure`（方法重组 L1+L2，不增参包装）→ `wrap`（增参包装，后续实现）；`full` 为旧版一步全做。
enum KoRegroupTransformPhase: String, CaseIterable, Equatable {
    case restructure
    case wrap
    case full

    init?(cliValue: String?) {
        guard let raw = cliValue?.trimmingCharacters(in: .whitespacesAndNewlines).lowercased(),
              !raw.isEmpty
        else {
            self = .full
            return
        }
        guard let phase = KoRegroupTransformPhase(rawValue: raw) else { return nil }
        self = phase
    }

    var wrapPolicy: KoRegroupWrapPolicy {
        switch self {
        case .restructure:
            return .directOnly
        case .wrap, .full:
            return .random
        }
    }
}

/// regroup 方法包装策略：`directOnly` 仅搬方法不改签名；`random` 含 syntheticParams / implWrapper。
enum KoRegroupWrapPolicy: Equatable {
    case directOnly
    case random
}
