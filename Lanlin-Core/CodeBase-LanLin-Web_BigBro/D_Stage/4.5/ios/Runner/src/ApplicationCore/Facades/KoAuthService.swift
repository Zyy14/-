//
//  KoAuthService.swift
//  Runner
//
//  认证服务门面：对外 API 不变，委托给 KoAuthenticateUseCase。
//

import Foundation

/// 认证调用构建器，封装 useCase 引用与调用参数，链式配置后执行
private struct KoAuthInvoker {
    private let ko_target: KoAuthenticateUseCase
    private var ko_inviteCode: String?
    private var ko_bindParams: [String: String]

    init(target: KoAuthenticateUseCase) {
        self.ko_target = target
        self.ko_bindParams = [:]
    }

    func ko_withInviteCode(_ code: String?) -> KoAuthInvoker {
        var copy = self
        copy.ko_inviteCode = code
        return copy
    }

    func ko_withBindParams(_ params: [String: String]) -> KoAuthInvoker {
        var copy = self
        copy.ko_bindParams = params
        return copy
    }

    /// 执行自动登录
    func ko_fireAutoLogin(completion: @escaping ([String: Any]) -> Void) {
        ko_target.ko_autoLogin(completion: completion)
    }

    /// 执行手动登录，携带构建器内的 inviteCode
    func ko_fireManualLogin(completion: @escaping ([String: Any]) -> Void) {
        ko_target.ko_manualLogin(inviteCode: ko_inviteCode, completion: completion)
    }

    /// 执行邀请码绑定，携带构建器内的 bindParams
    func ko_fireBindInviteCode(completion: @escaping (String) -> Void) {
        ko_target.ko_bindInviteCode(parameters: ko_bindParams, completion: completion)
    }
}

public class KoAuthService {

    private let ko_useCase: KoAuthenticateUseCase

    public init(useCase: KoAuthenticateUseCase) {
        self.ko_useCase = useCase
    }

    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        KoAuthInvoker(target: ko_useCase)
            .ko_fireAutoLogin(completion: completion)
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        KoAuthInvoker(target: ko_useCase)
            .ko_withInviteCode(inviteCode)
            .ko_fireManualLogin(completion: completion)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        KoAuthInvoker(target: ko_useCase)
            .ko_withBindParams(parameters)
            .ko_fireBindInviteCode(completion: completion)
    }
}
