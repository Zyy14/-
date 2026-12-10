//
//  KoConfigService.swift
//  Runner
//
//  配置服务门面：对外 API 不变，委托给 KoLoadAppConfigUseCase。
//

import Foundation

public class KoConfigService {

    private let ko_useCase: KoLoadAppConfigUseCase

    /// 以函数引用形式持有 useCase 的 config 执行入口
    private lazy var ko_configInvoker: (@escaping (_ success: Bool) -> Void) -> Void = ko_useCase.ko_getConfig

    /// 以函数引用形式持有 useCase 的 strategy 执行入口
    private lazy var ko_strategyInvoker: (@escaping (_ data: [String: Any]) -> Void) -> Void = ko_useCase.ko_getStrategy

    public init(useCase: KoLoadAppConfigUseCase) {
        self.ko_useCase = useCase
    }

    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        
        ko_routeConfigRequest(to: ko_configInvoker, completion: completion)
    }

    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        
        ko_routeStrategyRequest(to: ko_strategyInvoker, completion: completion)
    }
}

// MARK: - 内部转发层

private extension KoConfigService {

    /// 将 config 请求通过中介层转发给执行者
    func ko_routeConfigRequest(
        to invoker: (@escaping (_ success: Bool) -> Void) -> Void,
        completion: @escaping (_ success: Bool) -> Void
    ) {
        invoker(completion)
    }

    /// 将 strategy 请求通过中介层转发给执行者
    func ko_routeStrategyRequest(
        to invoker: (@escaping (_ data: [String: Any]) -> Void) -> Void,
        completion: @escaping (_ data: [String: Any]) -> Void
    ) {
        invoker(completion)
    }
}

extension KoConfigService: KoConfigFetchingPort {}
