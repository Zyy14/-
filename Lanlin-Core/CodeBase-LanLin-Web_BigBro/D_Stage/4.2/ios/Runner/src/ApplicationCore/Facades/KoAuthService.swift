//
//  KoAuthService.swift
//  Runner
//
//  认证服务门面：对外 API 不变，委托给 KoAuthenticateUseCase。
//

import Foundation

public class KoAuthService {

    private let ko_useCase: KoAuthenticateUseCase

    public init(useCase: KoAuthenticateUseCase) {
        self.ko_useCase = useCase
    }

    /// 自动登录入口，通过管道闭包转发至 UseCase
    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let executor = ko_resolveAutoLoginExecutor()
        executor(completion)
    }

    /// 手动登录入口，经由分层转发将邀请码与回调注入 UseCase
    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let handler = ko_buildManualLoginHandler(inviteCode: inviteCode)
        handler(completion)
    }

    /// 绑定邀请码，经参数透传管道后转发
    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        let forwarded = ko_forwardBindParameters(parameters)
        ko_useCase.ko_bindInviteCode(parameters: forwarded, completion: completion)
    }

    /// 返回自动登录的执行闭包
    private func ko_resolveAutoLoginExecutor() -> (@escaping ([String: Any]) -> Void) -> Void {
        let useCase = ko_useCase
        return { cb in useCase.ko_autoLogin(completion: cb) }
    }

    /// 构造手动登录的执行闭包，携带邀请码上下文
    private func ko_buildManualLoginHandler(inviteCode: String?) -> (@escaping ([String: Any]) -> Void) -> Void {
        let useCase = ko_useCase
        let code = inviteCode
        return { cb in useCase.ko_manualLogin(inviteCode: code, completion: cb) }
    }

    /// 透传绑定邀请码的参数，保持原始内容不变
    private func ko_forwardBindParameters(_ params: [String: String]) -> [String: String] {
        return params
    }
}
