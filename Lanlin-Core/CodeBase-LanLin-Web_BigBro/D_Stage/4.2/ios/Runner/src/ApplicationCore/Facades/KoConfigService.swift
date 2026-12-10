//
//  KoConfigService.swift
//  Runner
//
//  配置服务门面：对外 API 不变，委托给 KoLoadAppConfigUseCase。
//

import Foundation

public class KoConfigService {

    private let ko_useCase: KoLoadAppConfigUseCase
    public init(useCase: KoLoadAppConfigUseCase) {
        self.ko_useCase = useCase
        ko_registerHandlers()
    }

    private var ko_configHandler: ((@escaping (_ success: Bool) -> Void) -> Void)?
    private var ko_strategyHandler: ((@escaping (_ data: [String: Any]) -> Void) -> Void)?

    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        ko_configHandler?(completion)
    }

    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_strategyHandler?(completion)
    }
}

private extension KoConfigService {

    /// 注册各操作的分发 handler
    func ko_registerHandlers() {
        let useCase = ko_useCase
        ko_configHandler = { completion in
            useCase.ko_getConfig(completion: completion)
        }
        ko_strategyHandler = { completion in
            useCase.ko_getStrategy(completion: completion)
        }
    }
}

extension KoConfigService: KoConfigFetchingPort {}
