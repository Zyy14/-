//
//  KoLoginPresentationPrimaryAdapter.swift
//  Runner
//
//  登录页主适配器：聚合场景用例、钥匙串与会话、邀请码相关壳状态。
//

import Foundation

/// 场景调用上下文，以 Builder 风格描述一次场景分发请求
private struct KoSceneInvocation<T> {
    let execute: (@escaping (T) -> Void) -> Void

    /// 将上下文携带的执行动作应用到给定 completion
    func ko_dispatch(to completion: @escaping (T) -> Void) {
        execute(completion)
    }
}

public class KoLoginPresentationPrimaryAdapter: KoLoginPresentationDrivingPort {

    private let ko_scene: KoLoginScenePrimaryAdapter
    private let ko_keychain: KoKeychain
    private let ko_session: KoUserSessionPort
    private let ko_inviteFlags: KoLoginInviteAndFlagsPort
    private let ko_lastLoginKey = "lastLoginId"

    public init(
        scene: KoLoginScenePrimaryAdapter,
        keychain: KoKeychain,
        session: KoUserSessionPort,
        inviteFlags: KoLoginInviteAndFlagsPort
    ) {
        self.ko_scene = scene
        self.ko_keychain = keychain
        self.ko_session = session
        self.ko_inviteFlags = inviteFlags
    }

    // MARK: - KoLoginSceneDrivingPort

    public func ko_fetchRemoteAppConfig(completion: @escaping (_ success: Bool) -> Void) {
        ko_buildConfigInvocation().ko_dispatch(to: completion)
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_buildAutoLoginInvocation().ko_dispatch(to: completion)
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_buildManualLoginInvocation(inviteCode: inviteCode).ko_dispatch(to: completion)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        ko_buildBindInviteCodeInvocation(parameters: parameters).ko_dispatch(to: completion)
    }

    // MARK: - KoLoginInviteAndFlagsPort

    public var ko_launchBgName: String { ko_inviteFlags.ko_launchBgName }

    public var ko_inviteCode: String? {
        get { ko_inviteFlags.ko_inviteCode }
        set { ko_inviteFlags.ko_inviteCode = newValue }
    }

    public var ko_forceShowOtherMethod: Bool? { ko_inviteFlags.ko_forceShowOtherMethod }

    public var ko_showInvite: Bool { ko_inviteFlags.ko_showInvite }

    public var ko_strategy: [String: Any]? { ko_inviteFlags.ko_strategy }

    public var ko_userId: String { ko_inviteFlags.ko_userId }

    public var ko_googleKey: String { ko_inviteFlags.ko_googleKey }

    public var ko_isNewUser: Bool { ko_inviteFlags.ko_isNewUser }

    // MARK: - Keychain / session

    public func ko_hasHistoricalLoginKeychainEntry() -> Bool {
        return ko_keychain.ko_read(key: ko_lastLoginKey).map { _ in true } ?? false
    }

    public func ko_clearStoredUserCredential() {
        ko_session.ko_clearUserSession()
    }

    public func ko_persistLastLoginIdentifierAfterSuccess() {
        [ko_inviteFlags.ko_userId].forEach { ko_keychain.ko_save(value: $0, key: ko_lastLoginKey) }
    }

    // MARK: - Private

    /// 构建远端配置拉取的调用上下文
    private func ko_buildConfigInvocation() -> KoSceneInvocation<Bool> {
        let scene = ko_scene
        return KoSceneInvocation { completion in
            scene.ko_fetchRemoteAppConfig(completion: completion)
        }
    }

    /// 构建自动登录的调用上下文
    private func ko_buildAutoLoginInvocation() -> KoSceneInvocation<[String: Any]> {
        let scene = ko_scene
        return KoSceneInvocation { completion in
            scene.ko_autoLogin(completion: completion)
        }
    }

    /// 构建手动登录的调用上下文
    private func ko_buildManualLoginInvocation(inviteCode: String?) -> KoSceneInvocation<[String: Any]> {
        let scene = ko_scene
        return KoSceneInvocation { completion in
            scene.ko_manualLogin(inviteCode: inviteCode, completion: completion)
        }
    }

    /// 构建绑定邀请码的调用上下文
    private func ko_buildBindInviteCodeInvocation(parameters: [String: String]) -> KoSceneInvocation<String> {
        let scene = ko_scene
        return KoSceneInvocation { completion in
            scene.ko_bindInviteCode(parameters: parameters, completion: completion)
        }
    }

}
