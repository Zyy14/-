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

    /// 路由分发表：将操作键映射到对应的 auth 执行闭包
    private var ko_authRouteTable: [String: ([String: Any], @escaping ([String: Any]) -> Void) -> Void] = [:]

    public init(configFacade: KoConfigService, authFacade: KoAuthService) {
        self.ko_configFacade = configFacade
        self.ko_authFacade = authFacade
        ko_buildRouteTable()
    }

    public func ko_fetchRemoteAppConfig(completion: @escaping (_ success: Bool) -> Void) {
        let facade = ko_configFacade
        ko_dispatchConfigRequest(to: facade, completion: completion)
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        ko_routeAuthAction(key: "autoLogin", payload: [:], completion: completion)
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        var payload: [String: Any] = [:]
        if let code = inviteCode { payload["inviteCode"] = code }
        ko_routeAuthAction(key: "manualLogin", payload: payload, completion: completion)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        ko_authFacade.ko_bindInviteCode(parameters: parameters) { result in
            completion(result)
        }
    }
}

// MARK: - 路由表构建与分发
extension KoLoginScenePrimaryAdapter {

    /// 构建 auth 操作路由表（D3-层次解耦 / C1-方法组织重构）
    private func ko_buildRouteTable() {
        let auth = ko_authFacade
        ko_authRouteTable["autoLogin"] = { _, cb in
            auth.ko_autoLogin(completion: cb)
        }
        ko_authRouteTable["manualLogin"] = { payload, cb in
            let code = payload["inviteCode"] as? String
            auth.ko_manualLogin(inviteCode: code, completion: cb)
        }
    }

    /// 通过路由键分发 auth 操作（E2-策略表）
    private func ko_routeAuthAction(key: String, payload: [String: Any], completion: @escaping ([String: Any]) -> Void) {
        guard let handler = ko_authRouteTable[key] else { return }
        handler(payload, completion)
    }

    /// 将 config 请求分发到指定 facade（D1-封装级别调整）
    private func ko_dispatchConfigRequest(to facade: KoConfigService, completion: @escaping (Bool) -> Void) {
        facade.ko_getConfig(completion: completion)
    }
}
