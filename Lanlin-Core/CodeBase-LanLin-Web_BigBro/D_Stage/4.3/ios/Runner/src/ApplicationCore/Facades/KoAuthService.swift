//
//  KoAuthService.swift
//  Runner
//
//  认证服务门面：对外 API 不变，委托给 KoAuthenticateUseCase。
//

import Foundation

/// 认证操作描述，携带执行所需上下文
private struct KoAuthOperation {
    let ko_dictCallback: (([String: Any]) -> Void)?
    let ko_strCallback: ((String) -> Void)?
    let ko_inviteCode: String??
    let ko_bindParams: [String: String]?
    let ko_route: String

    static func ko_autoLoginOp(completion: @escaping ([String: Any]) -> Void) -> KoAuthOperation {
        KoAuthOperation(ko_dictCallback: completion, ko_strCallback: nil, ko_inviteCode: nil, ko_bindParams: nil, ko_route: "auto")
    }

    static func ko_manualLoginOp(inviteCode: String?, completion: @escaping ([String: Any]) -> Void) -> KoAuthOperation {
        KoAuthOperation(ko_dictCallback: completion, ko_strCallback: nil, ko_inviteCode: inviteCode, ko_bindParams: nil, ko_route: "manual")
    }

    static func ko_bindOp(parameters: [String: String], completion: @escaping (String) -> Void) -> KoAuthOperation {
        KoAuthOperation(ko_dictCallback: nil, ko_strCallback: completion, ko_inviteCode: nil, ko_bindParams: parameters, ko_route: "bind")
    }
}

public class KoAuthService {

    private let ko_useCase: KoAuthenticateUseCase

    public init(useCase: KoAuthenticateUseCase) {
        self.ko_useCase = useCase
    }

    public func ko_autoLogin(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_dispatch(operation: .ko_autoLoginOp(completion: completion))
    }

    public func ko_manualLogin(inviteCode: String?, completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_dispatch(operation: .ko_manualLoginOp(inviteCode: inviteCode, completion: completion))
    }

    public func ko_bindInviteCode(parameters: [String: String], completion: @escaping (String) -> Void) {
        ko_dispatch(operation: .ko_bindOp(parameters: parameters, completion: completion))
    }

    /// 统一操作路由，根据 operation.ko_route 分发至对应用例方法
    private func ko_dispatch(operation: KoAuthOperation) {
        switch operation.ko_route {
        case "auto":
            guard let cb = operation.ko_dictCallback else { return }
            ko_useCase.ko_autoLogin(completion: cb)
        case "manual":
            guard let cb = operation.ko_dictCallback else { return }
            ko_useCase.ko_manualLogin(inviteCode: operation.ko_inviteCode ?? nil, completion: cb)
        case "bind":
            guard let cb = operation.ko_strCallback, let params = operation.ko_bindParams else { return }
            ko_useCase.ko_bindInviteCode(parameters: params, completion: cb)
        default:
            break
        }
    }
}
