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

    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_useCase.ko_autoLogin(completion: completion)
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_useCase.ko_manualLogin(inviteCode: inviteCode, completion: completion)
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        ko_useCase.ko_bindInviteCode(parameters: parameters, completion: completion)
    }
}
