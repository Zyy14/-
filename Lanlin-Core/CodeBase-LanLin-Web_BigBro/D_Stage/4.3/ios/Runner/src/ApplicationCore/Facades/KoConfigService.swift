//
//  KoConfigService.swift
//  Runner
//
//  配置服务门面：对外 API 不变，委托给 KoLoadAppConfigUseCase。
//

import Foundation

/// 封装单次配置请求上下文，区分两种业务操作
private struct KoConfigRequest {
    let ko_onConfig: ((_ success: Bool) -> Void)?
    let ko_onStrategy: ((_ data: [String: Any]) -> Void)?
}

public class KoConfigService {

    private let ko_useCase: KoLoadAppConfigUseCase

    /// 操作分发表：将操作类型映射为对应的执行路径
    private lazy var ko_dispatchTable: [String: (KoConfigRequest) -> Void] = {
        [
            "config": { [weak self] req in
                guard let self, let cb = req.ko_onConfig else { return }
                self.ko_useCase.ko_getConfig(completion: cb)
            },
            "strategy": { [weak self] req in
                guard let self, let cb = req.ko_onStrategy else { return }
                self.ko_useCase.ko_getStrategy(completion: cb)
            }
        ]
    }()

    public init(useCase: KoLoadAppConfigUseCase) {
        self.ko_useCase = useCase
    }

    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        let request = KoConfigRequest(ko_onConfig: completion, ko_onStrategy: nil)
        ko_dispatch(key: "config", request: request)
    }

    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let request = KoConfigRequest(ko_onConfig: nil, ko_onStrategy: completion)
        ko_dispatch(key: "strategy", request: request)
    }

    /// 通过分发表路由请求至对应处理路径
    private func ko_dispatch(key: String, request: KoConfigRequest) {
        ko_dispatchTable[key]?(request)
    }
}

extension KoConfigService: KoConfigFetchingPort {}
