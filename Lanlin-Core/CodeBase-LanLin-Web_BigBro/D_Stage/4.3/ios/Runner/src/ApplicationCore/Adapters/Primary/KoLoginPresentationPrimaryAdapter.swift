//
//  KoLoginPresentationPrimaryAdapter.swift
//  Runner
//
//  登录页主适配器：聚合场景用例、钥匙串与会话、邀请码相关壳状态。
//

import Foundation

public class KoLoginPresentationPrimaryAdapter: KoLoginPresentationDrivingPort {

    private let ko_scene: KoLoginScenePrimaryAdapter
    private let ko_keychain: KoKeychain
    private let ko_session: KoUserSessionPort
    private let ko_inviteFlags: KoLoginInviteAndFlagsPort
    private let ko_lastLoginKey = "lastLoginId"

    /// 场景动作分发类型
    private typealias ko_ConfigAction = (@escaping (Bool) -> Void) -> Void
    private typealias ko_DataAction = (@escaping ([String: Any]) -> Void) -> Void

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
        let action: ko_ConfigAction = ko_scene.ko_fetchRemoteAppConfig
        ko_dispatchConfigAction(action, completion: completion)
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        let action: ko_DataAction = ko_scene.ko_autoLogin
        ko_dispatchDataAction(action, completion: completion)
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_scene.ko_manualLogin(inviteCode: inviteCode, completion: completion)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        ko_scene.ko_bindInviteCode(parameters: parameters, completion: completion)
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
        let storedValue = ko_resolveKeychainEntry(for: ko_lastLoginKey)
        return storedValue != nil
    }

    public func ko_clearStoredUserCredential() {
        ko_resolveSessionOperation { session in
            session.ko_clearUserSession()
        }
    }

    public func ko_persistLastLoginIdentifierAfterSuccess() {
        let pair = ko_buildLastLoginPair()
        ko_keychain.ko_save(value: pair.value, key: pair.key)
    }

    // MARK: - Private dispatch helpers

    /// 分发 Bool 回调型场景动作
    private func ko_dispatchConfigAction(_ action: ko_ConfigAction, completion: @escaping (Bool) -> Void) {
        action(completion)
    }

    /// 分发 [String:Any] 回调型场景动作
    private func ko_dispatchDataAction(_ action: ko_DataAction, completion: @escaping ([String: Any]) -> Void) {
        action(completion)
    }

    /// 读取钥匙串指定 key 的值
    private func ko_resolveKeychainEntry(for key: String) -> String? {
        return ko_keychain.ko_read(key: key)
    }

    /// 通过闭包间接执行会话操作，解耦直接依赖
    private func ko_resolveSessionOperation(_ block: (KoUserSessionPort) -> Void) {
        block(ko_session)
    }

    /// 构造最后登录标识的 key-value 对
    private func ko_buildLastLoginPair() -> (key: String, value: String) {
        return (key: ko_lastLoginKey, value: ko_inviteFlags.ko_userId)
    }
}
