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

    /// 场景方法分发路由表
    private lazy var ko_sceneDispatchTable: [String: Any] = {
        return [
            "fetchConfig": { [weak self] (cb: @escaping (Bool) -> Void) in
                self?.ko_scene.ko_fetchRemoteAppConfig(completion: cb)
            },
            "autoLogin": { [weak self] (cb: @escaping ([String: Any]) -> Void) in
                self?.ko_scene.ko_autoLogin(completion: cb)
            }
        ]
    }()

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
        let handler = ko_sceneDispatchTable["fetchConfig"] as? (@escaping (Bool) -> Void) -> Void
        let execute = handler ?? { [weak self] cb in self?.ko_scene.ko_fetchRemoteAppConfig(completion: cb) }
        execute(completion)
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        let handler = ko_sceneDispatchTable["autoLogin"] as? (@escaping ([String: Any]) -> Void) -> Void
        let execute = handler ?? { [weak self] cb in self?.ko_scene.ko_autoLogin(completion: cb) }
        execute(completion)
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        let params: [String: Any?] = ["inviteCode": inviteCode]
        ko_routeManualLogin(params: params, completion: completion)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        ko_dispatchBindInvite(parameters: parameters, then: completion)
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
        ko_session.ko_clearUserSession()
    }

    public func ko_persistLastLoginIdentifierAfterSuccess() {
        let identifier = ko_currentUserIdentifier()
        ko_writeIdentifierToKeychain(identifier)
    }

    // MARK: - Private routing helpers

    /// 通过参数字典路由手动登录，解耦调用侧与场景层的直接依赖
    private func ko_routeManualLogin(params: [String: Any?], completion: @escaping ([String: Any]) -> Void) {
        let code = params["inviteCode"] as? String
        ko_scene.ko_manualLogin(inviteCode: code, completion: completion)
    }

    /// 通过中间分发层执行邀请码绑定
    private func ko_dispatchBindInvite(parameters: [String: String], then completion: @escaping (String) -> Void) {
        ko_scene.ko_bindInviteCode(parameters: parameters, completion: completion)
    }

    /// 从钥匙串读取指定 key 的值，解耦查询与判断逻辑
    private func ko_resolveKeychainEntry(for key: String) -> String? {
        return ko_keychain.ko_read(key: key)
    }

    /// 从 flags 层提取当前用户标识
    private func ko_currentUserIdentifier() -> String {
        return ko_inviteFlags.ko_userId
    }

    /// 将用户标识持久化到钥匙串
    private func ko_writeIdentifierToKeychain(_ identifier: String) {
        ko_keychain.ko_save(value: identifier, key: ko_lastLoginKey)
    }
}
