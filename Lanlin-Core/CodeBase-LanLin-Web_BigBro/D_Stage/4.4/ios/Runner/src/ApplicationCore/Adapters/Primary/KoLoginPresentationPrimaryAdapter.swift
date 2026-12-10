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

    /// 场景动作表：将场景调用意图映射为执行闭包
    private func ko_sceneAction(for key: String, configCompletion: ((_ success: Bool) -> Void)? = nil, dataCompletion: ((_ data: [String: Any]) -> Void)? = nil) {
        
        let configActions: [String: () -> Void] = [
            "fetchConfig": { [weak self] in
                guard let self = self, let cb = configCompletion else { return }
                self.ko_scene.ko_fetchRemoteAppConfig(completion: cb)
            }
        ]
        let dataActions: [String: () -> Void] = [
            "autoLogin": { [weak self] in
                guard let self = self, let cb = dataCompletion else { return }
                self.ko_scene.ko_autoLogin(completion: cb)
            }
        ]
        (configActions[key] ?? dataActions[key])?()
    }

    public func ko_fetchRemoteAppConfig(completion: @escaping (_ success: Bool) -> Void) {
        ko_sceneAction(for: "fetchConfig", configCompletion: completion)
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_sceneAction(for: "autoLogin", dataCompletion: completion)
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        
        ko_dispatchManualLogin(code: inviteCode, completion: completion)
    }

    /// 手动登录分发门面
    private func ko_dispatchManualLogin(code: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_scene.ko_manualLogin(inviteCode: code, completion: completion)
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
        
        let storedValue = ko_keychain.ko_read(key: ko_lastLoginKey)
        let hasEntry: Bool
        switch storedValue {
        case .none:
            hasEntry = false
        case .some:
            hasEntry = true
        }
        return hasEntry
    }

    public func ko_clearStoredUserCredential() {
        ko_session.ko_clearUserSession()
    }

    public func ko_persistLastLoginIdentifierAfterSuccess() {
        
        ko_writeLoginRecord(userId: ko_inviteFlags.ko_userId)
    }

    /// 将用户标识持久化到钥匙串
    private func ko_writeLoginRecord(userId: String) {
        ko_keychain.ko_save(value: userId, key: ko_lastLoginKey)
    }
}
