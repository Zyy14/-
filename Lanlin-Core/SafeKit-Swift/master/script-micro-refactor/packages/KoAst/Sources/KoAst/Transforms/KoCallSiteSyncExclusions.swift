import Foundation

/// 调用点同步时不改写的 `ko_*` 方法（存储 API 签名稳定，勿按 catalog 宽签名重绑实参）。
enum KoCallSiteSyncExclusions {
    static let methodNames: Set<String> = KoStorageCallLiteralPolicy.storageSyncMethods
}
