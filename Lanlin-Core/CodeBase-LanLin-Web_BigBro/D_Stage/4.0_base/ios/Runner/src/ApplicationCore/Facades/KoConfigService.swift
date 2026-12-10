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
    }

    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        ko_useCase.ko_getConfig(completion: completion)
    }

    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        ko_useCase.ko_getStrategy(completion: completion)
    }
}

extension KoConfigService: KoConfigFetchingPort {}
