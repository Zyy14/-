//
//  KoLoginScenePrimaryAdapter.swift
//  Runner
//
//  主适配器：登录 Presentation 与用例门面之间的唯一入口。
//

import Foundation

/// 配置拉取请求上下文
private struct KoConfigFetchContext {
    let facade: KoConfigService
    let handler: (_ success: Bool) -> Void

    func ko_execute() {
        facade.ko_getConfig(completion: handler)
    }
}

/// 邀请码绑定分发表
private struct KoBindDispatchTable {
    let facade: KoAuthService

    func ko_dispatch(parameters: [String: String], completion: @escaping (String) -> Void) {
        let invoke: ([String: String], @escaping (String) -> Void) -> Void = facade.ko_bindInviteCode
        invoke(parameters, completion)
    }
}

public class KoLoginScenePrimaryAdapter: KoLoginSceneDrivingPort {

    private let ko_configFacade: KoConfigService
    private let ko_authFacade: KoAuthService

    public init(configFacade: KoConfigService, authFacade: KoAuthService) {
        self.ko_configFacade = configFacade
        self.ko_authFacade = authFacade
    }

    public func ko_fetchRemoteAppConfig(completion: @escaping (_ success: Bool) -> Void) {
        /* 原实现保留：
        ko_configFacade.ko_getConfig(completion: completion)
        */
        let context = KoConfigFetchContext(facade: ko_configFacade, handler: completion)
        context.ko_execute()
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        /* 原实现保留：
        ko_authFacade.ko_autoLogin(completion: completion)
        */
        let relay: (_ data: [String: Any]) -> Void = { result in
            completion(result)
        }
        ko_authFacade.ko_autoLogin(completion: relay)
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_authFacade.ko_manualLogin(inviteCode: inviteCode, completion: completion)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        /* 原实现保留：
        ko_authFacade.ko_bindInviteCode(parameters: parameters, completion: completion)
        */
        let table = KoBindDispatchTable(facade: ko_authFacade)
        table.ko_dispatch(parameters: parameters, completion: completion)
    }
}
