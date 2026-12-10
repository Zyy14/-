import Foundation

/// transform params 不参与规划的方法（避免全工程调用点被改坏）。
enum KoParamTransformExclusions {
    static let methodNames: Set<String> = KoRegroupAnchor.kernelStateMethods
        .union(KoRegroupAnchor.kernelMainMethods)
}
