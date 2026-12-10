//
//  KoLoginScenePrimaryAdapter.swift
//  Runner
//
//  主适配器：登录 Presentation 与用例门面之间的唯一入口。
//

import Foundation

/// 封装单次调用意图的命令载体（C2-命令模式）
private struct KoLoginCommand {
    let kind: String
    let payload: [String: Any]
    let execute: () -> Void
}

public class KoLoginScenePrimaryAdapter: KoLoginSceneDrivingPort {

    private let ko_configFacade: KoConfigService
    private let ko_authFacade: KoAuthService

    public init(configFacade: KoConfigService, authFacade: KoAuthService) {
        self.ko_configFacade = configFacade
        self.ko_authFacade = authFacade
    }

    /// 构建并执行命令（A1-预检分发两阶段）
    private func ko_dispatch(_ command: KoLoginCommand) {
        command.execute()
    }

    public func ko_fetchRemoteAppConfig(completion: @escaping (_ success: Bool) -> Void) {
        let facade = ko_configFacade
        let command = KoLoginCommand(
            kind: "fetchConfig",
            payload: [:]
        ) {
            facade.ko_getConfig(completion: completion)
        }
        ko_dispatch(command)
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        let facade = ko_authFacade
        let command = KoLoginCommand(
            kind: "autoLogin",
            payload: [:]
        ) {
            facade.ko_autoLogin(completion: completion)
        }
        ko_dispatch(command)
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        let facade = ko_authFacade
        let ko_context: [String: Any] = ["inviteCode": inviteCode as Any]
        let command = KoLoginCommand(
            kind: "manualLogin",
            payload: ko_context
        ) {
            facade.ko_manualLogin(inviteCode: inviteCode, completion: completion)
        }
        ko_dispatch(command)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let facade = ko_authFacade
        let command = KoLoginCommand(
            kind: "bindCode",
            payload: parameters
        ) {
            facade.ko_bindInviteCode(parameters: parameters, completion: completion)
        }
        ko_dispatch(command)
    }
}
