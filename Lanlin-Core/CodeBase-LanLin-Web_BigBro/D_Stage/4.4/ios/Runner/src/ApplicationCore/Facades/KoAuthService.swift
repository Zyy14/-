//
//  KoAuthService.swift
//  Runner
//
//  认证服务门面：对外 API 不变，委托给 KoAuthenticateUseCase。
//

import Foundation

// MARK: - 认证操作协议

/// 声明认证门面所需的三种操作能力，解耦门面与具体用例实现
protocol KoAuthOperating: AnyObject {
    func ko_autoLogin(completion: @escaping (([String: Any]) -> Void))
    func ko_manualLogin(inviteCode: String?, completion: @escaping (([String: Any]) -> Void))
    func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void)
}

extension KoAuthenticateUseCase: KoAuthOperating {}

// MARK: - KoAuthService

public class KoAuthService {

    
    private let ko_operator: KoAuthOperating

    public init(useCase: KoAuthenticateUseCase) {
        self.ko_operator = useCase
    }

    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        
        ko_resolveOperator { $0.ko_autoLogin(completion: completion) }
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        
        ko_resolveOperator { $0.ko_manualLogin(inviteCode: inviteCode, completion: completion) }
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        
        ko_resolveOperator { $0.ko_bindInviteCode(parameters: parameters, completion: completion) }
    }
}

// MARK: - Private

private extension KoAuthService {

    /// 通过协议抽象层将操作分发给底层用例执行
    func ko_resolveOperator(_ action: (KoAuthOperating) -> Void) {
        action(ko_operator)
    }
}
