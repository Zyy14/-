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
    
    // MARK: - Core Services
    public lazy var ko_networkClient: KoNetworkClient = {
        return KoNetworkClient()
    }()
    
    public lazy var ko_encryption: KoEncryption = {
        return KoEncryption()
    }()
    
    public lazy var ko_keychain: KoKeychain = {
        return KoKeychain()
    }()
    
    // MARK: - Repositories
    public lazy var ko_userRepository: KoUserRepository = {
        return KoUserRepository()
    }()
    
    public lazy var ko_configRepository: KoConfigRepository = {
        return KoConfigRepository()
    }()
    
    public lazy var ko_orderRepository: KoOrderRepository = {
        return KoOrderRepository()
    }()
    
    // MARK: - Services
    public lazy var ko_authService: KoAuthService = {
        return KoAuthService()
    }()
    
    public lazy var ko_configService: KoConfigService = {
        return KoConfigService()
    }()
    
    public lazy var ko_iapService: KoIAPService = {
        return KoIAPService()
    }()
    
    public lazy var ko_analyticsService: KoAnalyticsManager = {
        return KoAnalyticsManager()
    }()
    
    public lazy var ko_languageService: KoLanguageManager = {
        return KoLanguageManager()
    }()
    
    // MARK: - Helpers
    public lazy var ko_deviceInfoHelper: KoDeviceInfoHelper = {
        return KoDeviceInfoHelper()
    }()
    
    // MARK: - Initialization
    private override init() {
        super.init()
    }
}
