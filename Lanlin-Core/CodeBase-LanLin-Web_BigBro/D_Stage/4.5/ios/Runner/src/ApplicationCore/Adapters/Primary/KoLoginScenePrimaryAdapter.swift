//
//  KoLoginScenePrimaryAdapter.swift
//  Runner
//
//  主适配器：登录 Presentation 与用例门面之间的唯一入口。
//

import Foundation

// MARK: - 管道载体：携带 facade 引用与完成回调，链式触发执行
private class KoAdapterPipeline<T> {

    private var ko_work: (() -> Void)?

    /// 绑定一个延迟执行的工作单元
    @discardableResult
    func ko_bind(_ block: @escaping () -> Void) -> KoAdapterPipeline<T> {
        ko_work = block
        return self
    }

    /// 触发管道执行
    func ko_fire() {
        ko_work?()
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
        let facade = ko_configFacade
        KoAdapterPipeline<Bool>()
            .ko_bind { facade.ko_getConfig(completion: completion) }
            .ko_fire()
    }

    public func ko_autoLogin(completion: @escaping (_ data: [String: Any]) -> Void) {
        let facade = ko_authFacade
        KoAdapterPipeline<[String: Any]>()
            .ko_bind { facade.ko_autoLogin(completion: completion) }
            .ko_fire()
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping (_ data: [String: Any]) -> Void) {
        let facade = ko_authFacade
        let code = inviteCode
        KoAdapterPipeline<[String: Any]>()
            .ko_bind { facade.ko_manualLogin(inviteCode: code, completion: completion) }
            .ko_fire()
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let facade = ko_authFacade
        let params = parameters
        KoAdapterPipeline<String>()
            .ko_bind { facade.ko_bindInviteCode(parameters: params, completion: completion) }
            .ko_fire()
    }
}
