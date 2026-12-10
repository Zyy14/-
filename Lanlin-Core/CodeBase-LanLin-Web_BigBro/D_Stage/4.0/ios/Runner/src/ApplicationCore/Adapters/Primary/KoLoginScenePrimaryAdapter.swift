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

    public init(configFacade: KoConfigService, authFacade: KoAuthService) {
        self.ko_configFacade = configFacade
        self.ko_authFacade = authFacade
    }

    public func ko_fetchRemoteAppConfig(completion: @escaping (_ success: Bool) -> Void) {
        ko_configFacade.ko_getConfig(completion: completion)
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_authFacade.ko_autoLogin(completion: completion)
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_authFacade.ko_manualLogin(inviteCode: inviteCode, completion: completion)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        ko_authFacade.ko_bindInviteCode(parameters: parameters, completion: completion)
    }
}
