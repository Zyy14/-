//
//  KoConfigService.swift
//  Runner
//
//  配置服务门面：对外 API 不变，委托给 KoLoadAppConfigUseCase。
//

import Foundation

/// 描述一次配置拉取调用意图，携带执行体与回调
private struct KoConfigInvocation<T> {
    let execute: (@escaping (T) -> Void) -> Void
    let completion: (T) -> Void

    /// 触发调用意图
    func ko_resolve() {
        execute(completion)
    }
}

public class KoConfigService {

    private let ko_useCase: KoLoadAppConfigUseCase

    public init(useCase: KoLoadAppConfigUseCase) {
        self.ko_useCase = useCase
    }

    public func ko_getConfig(completion: @escaping ((_ success: Bool) -> Void)) {
        let invocation = KoConfigInvocation<Bool>(
            execute: { [ko_useCase] cb in ko_useCase.ko_getConfig(completion: cb) },
            completion: completion
        )
        invocation.ko_resolve()
    }

    public func ko_getStrategy(completion: @escaping ((_ data: [String: Any]) -> Void)) {
        let invocation = KoConfigInvocation<[String: Any]>(
            execute: { [ko_useCase] cb in ko_useCase.ko_getStrategy(completion: cb) },
            completion: completion
        )
        invocation.ko_resolve()
    }
}

extension KoConfigService: KoConfigFetchingPort {}
