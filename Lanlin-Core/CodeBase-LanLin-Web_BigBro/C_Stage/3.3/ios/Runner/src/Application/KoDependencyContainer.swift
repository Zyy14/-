//
//  KoDependencyContainer.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 依赖注入容器
public class KoDependencyContainer: NSObject {
    
    // MARK: - Singleton
    public static let `default` = KoDependencyContainer()
    
    private var ko_resolvedInstances: [String: AnyObject] = [:]
    
    // MARK: - Core Services
    public var ko_networkClient: KoNetworkClient {
        return ko_resolve { KoNetworkClient() }
    }
    
    public var ko_encryption: KoEncryption {
        return ko_resolve { KoEncryption() }
    }
    
    public var ko_keychain: KoKeychain {
        return ko_resolve { KoKeychain() }
    }
    
    // MARK: - Repositories
    public var ko_userRepository: KoUserRepository {
        return ko_resolve { KoUserRepository() }
    }
    
    public var ko_configRepository: KoConfigRepository {
        return ko_resolve { KoConfigRepository() }
    }
    
    public var ko_orderRepository: KoOrderRepository {
        return ko_resolve { KoOrderRepository() }
    }
    
    // MARK: - Services
    public var ko_authService: KoAuthService {
        return ko_resolve { KoAuthService() }
    }
    
    public var ko_configService: KoConfigService {
        return ko_resolve { KoConfigService() }
    }
    
    public var ko_iapService: KoIAPService {
        return ko_resolve { KoIAPService() }
    }
    
    public var ko_analyticsService: KoAnalyticsManager {
        return ko_resolve { KoAnalyticsManager() }
    }
    
    public var ko_languageService: KoLanguageManager {
        return ko_resolve { KoLanguageManager() }
    }
    
    // MARK: - Helpers
    public var ko_deviceInfoHelper: KoDeviceInfoHelper {
        return ko_resolve { KoDeviceInfoHelper() }
    }
    
    // MARK: - Initialization
    private override init() {
        super.init()
    }
    
    /// 基于类型键的单例解析器，首次访问时通过工厂闭包创建并缓存实例
    private func ko_resolve<T: AnyObject>(_ factory: () -> T) -> T {
        let typeKey = String(describing: T.self)
        if let cached = ko_resolvedInstances[typeKey] as? T {
            return cached
        }
        let instance = factory()
        ko_resolvedInstances[typeKey] = instance
        return instance
    }
}
