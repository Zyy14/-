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
    
    // MARK: - Service Cache
    private var ko_serviceCache: [String: Any] = [:]
    
    // MARK: - Core Services
    public lazy var ko_networkClient: KoNetworkClient = {
        
        return ko_resolveOrCreate(KoNetworkClient.self) { KoNetworkClient() }
    }()
    
    public lazy var ko_encryption: KoEncryption = {
        
        return ko_resolveOrCreate(KoEncryption.self) { KoEncryption() }
    }()
    
    public lazy var ko_keychain: KoKeychain = {
        
        return ko_resolveOrCreate(KoKeychain.self) { KoKeychain() }
    }()
    
    // MARK: - Repositories
    public lazy var ko_userRepository: KoUserRepository = {
        
        return ko_resolveOrCreate(KoUserRepository.self) { KoUserRepository() }
    }()
    
    public lazy var ko_configRepository: KoConfigRepository = {
        
        return ko_resolveOrCreate(KoConfigRepository.self) { KoConfigRepository() }
    }()
    
    public lazy var ko_orderRepository: KoOrderRepository = {
        
        return ko_resolveOrCreate(KoOrderRepository.self) { KoOrderRepository() }
    }()
    
    // MARK: - Services
    public lazy var ko_authService: KoAuthService = {
        
        return ko_resolveOrCreate(KoAuthService.self) { KoAuthService() }
    }()
    
    public lazy var ko_configService: KoConfigService = {
        
        return ko_resolveOrCreate(KoConfigService.self) { KoConfigService() }
    }()
    
    public lazy var ko_iapService: KoIAPService = {
        
        return ko_resolveOrCreate(KoIAPService.self) { KoIAPService() }
    }()
    
    public lazy var ko_analyticsService: KoAnalyticsManager = {
        
        return ko_resolveOrCreate(KoAnalyticsManager.self) { KoAnalyticsManager() }
    }()
    
    public lazy var ko_languageService: KoLanguageManager = {
        
        return ko_resolveOrCreate(KoLanguageManager.self) { KoLanguageManager() }
    }()
    
    // MARK: - Helpers
    public lazy var ko_deviceInfoHelper: KoDeviceInfoHelper = {
        
        return ko_resolveOrCreate(KoDeviceInfoHelper.self) { KoDeviceInfoHelper() }
    }()
    
    // MARK: - Initialization
    private override init() {
        super.init()
    }
    
    // MARK: - Service Resolution
    /// 服务解析与创建
    private func ko_resolveOrCreate<T>(_ type: T.Type, factory: () -> T) -> T {
        let serviceKey = String(describing: type)
        if let cached = ko_serviceCache[serviceKey] as? T {
            return cached
        }
        let instance = factory()
        ko_serviceCache[serviceKey] = instance
        return instance
    }
}
