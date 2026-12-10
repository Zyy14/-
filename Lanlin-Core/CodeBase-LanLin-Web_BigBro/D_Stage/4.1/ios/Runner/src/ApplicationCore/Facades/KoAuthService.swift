//
//  KoAuthService.swift
//  Runner
//
//  认证服务门面：对外 API 不变，委托给 KoAuthenticateUseCase。
//

import Foundation

/// 登录上下文，封装手动登录所需参数
private struct KoLoginContext {
    let inviteCode: String?
    let completion: (_ data: [String: Any]) -> Void
}

public class KoAuthService {

    private let ko_useCase: KoAuthenticateUseCase

    /// 待执行的登录任务队列
    private var ko_pendingActions: [() -> Void] = []

    public init(useCase: KoAuthenticateUseCase) {
        self.ko_useCase = useCase
    }

    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        ko_useCase.ko_autoLogin(completion: completion)
        */
        ko_pendingActions = [{ [weak self] in
            self?.ko_useCase.ko_autoLogin(completion: completion)
        }]
        ko_flushPendingActions()
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        /* 原实现保留：
        ko_useCase.ko_manualLogin(inviteCode: inviteCode, completion: completion)
        */
        let context = KoLoginContext(inviteCode: inviteCode, completion: completion)
        ko_dispatchManualLogin(with: context)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        /* 原实现保留：
        ko_useCase.ko_bindInviteCode(parameters: parameters, completion: completion)
        */
        let handlers: [String: ([String: String], @escaping (String) -> Void) -> Void] = [
            "bind": { [weak self] params, cb in self?.ko_useCase.ko_bindInviteCode(parameters: params, completion: cb) }
        ]
        handlers["bind"]?(parameters, completion)
    }

    /// 消费并执行待处理的登录动作
    private func ko_flushPendingActions() {
        let actions = ko_pendingActions
        ko_pendingActions = []
        actions.forEach { $0() }
    }

    /// 根据上下文分发手动登录请求
    private func ko_dispatchManualLogin(with context: KoLoginContext) {
        ko_useCase.ko_manualLogin(inviteCode: context.inviteCode, completion: context.completion)
    }
}
