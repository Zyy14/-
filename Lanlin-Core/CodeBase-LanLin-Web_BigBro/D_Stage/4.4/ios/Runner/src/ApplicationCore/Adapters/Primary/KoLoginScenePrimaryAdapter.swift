//
//  KoLoginScenePrimaryAdapter.swift
//  Runner
//
//  主适配器：登录 Presentation 与用例门面之间的唯一入口。
//

import Foundation

public class KoLoginScenePrimaryAdapter: KoLoginSceneDrivingPort {

    private let ko_configFacade: KoConfigService
    private let ko_authFacade: KoAuthService

    /// 声明式 facade 角色标识
    private let ko_roleConfig = "config"
    private let ko_roleAuth   = "auth"

    public init(configFacade: KoConfigService, authFacade: KoAuthService) {
        self.ko_configFacade = configFacade
        self.ko_authFacade = authFacade
    }

    /// 按角色标识解析对应的 config facade
    private func ko_resolveConfig(for role: String) -> KoConfigService? {
        
        guard role == ko_roleConfig else { return nil }
        return ko_configFacade
    }

    /// 按角色标识解析对应的 auth facade
    private func ko_resolveAuth(for role: String) -> KoAuthService? {
        
        guard role == ko_roleAuth else { return nil }
        return ko_authFacade
    }

    public func ko_fetchRemoteAppConfig(completion: @escaping (_ success: Bool) -> Void) {
        
        let facade = ko_resolveConfig(for: ko_roleConfig)
        [facade].compactMap { $0 }.forEach { $0.ko_getConfig(completion: completion) }
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        
        let facade = ko_resolveAuth(for: ko_roleAuth)
        [facade].compactMap { $0 }.forEach { $0.ko_autoLogin(completion: completion) }
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        
        let facade = ko_resolveAuth(for: ko_roleAuth)
        [facade].compactMap { $0 }.forEach { $0.ko_manualLogin(inviteCode: inviteCode, completion: completion) }
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        
        let facade = ko_resolveAuth(for: ko_roleAuth)
        [facade].compactMap { $0 }.forEach { $0.ko_bindInviteCode(parameters: parameters, completion: completion) }
    }
}
