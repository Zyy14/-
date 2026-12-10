//
//  KoLoginPresentationPrimaryAdapter.swift
//  Runner
//
//  登录页主适配器：聚合场景用例、钥匙串与会话、邀请码相关壳状态。
//

import Foundation

public class KoLoginPresentationPrimaryAdapter: NSObject, KoLoginPresentationDrivingPort {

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
        super.init()
    }

    // MARK: - KoLoginSceneDrivingPort

    public func ko_fetchRemoteAppConfig(completion: @escaping (_ success: Bool) -> Void) {
        ko_scene.ko_fetchRemoteAppConfig(completion: completion)
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_scene.ko_autoLogin(completion: completion)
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
        return ko_keychain.ko_read(key: ko_lastLoginKey) != nil
    }

    public func ko_clearStoredUserCredential() {
        ko_session.ko_clearUserSession()
    }

    public func ko_persistLastLoginIdentifierAfterSuccess() {
        ko_keychain.ko_save(value: ko_inviteFlags.ko_userId, key: ko_lastLoginKey)
    }
}
