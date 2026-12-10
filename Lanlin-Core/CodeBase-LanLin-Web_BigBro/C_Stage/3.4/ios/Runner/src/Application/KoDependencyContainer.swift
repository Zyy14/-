//
//  KoDependencyContainer.swift
//  Runner
//
//  Created by Refactor on 2026/01/16.
//

import Foundation

/// 依赖注入容器
public class KoDependencyContainer {
    
    // MARK: - Singleton
    public static let `default` = KoDependencyContainer()
    
    // MARK: - Core Services
    public lazy var ko_networkClient: KoNetworkClient = {
        return self.createNetworkClient()
    }()
    
    public lazy var ko_encryption: KoEncryption = {
        return self.createEncryption()
    }()
    
    public lazy var ko_keychain: KoKeychain = {
        return self.createKeychain()
    }()
    
    // MARK: - Repositories
    public lazy var ko_userRepository: KoUserRepository = {
        return self.createUserRepository()
    }()
    
    public lazy var ko_configRepository: KoConfigRepository = {
        return self.createConfigRepository()
    }()
    
    public lazy var ko_orderRepository: KoOrderRepository = {
        return self.createOrderRepository()
    }()
    
    // MARK: - Services
    public lazy var ko_authService: KoAuthService = {
        return self.createAuthService()
    }()
    
    public lazy var ko_configService: KoConfigService = {
        return self.createConfigService()
    }()
    
    public lazy var ko_iapService: KoIAPService = {
        return self.createIAPService()
    }()
    
    public lazy var ko_analyticsService: KoAnalyticsManager = {
        return self.createAnalyticsService()
    }()
    
    public lazy var ko_languageService: KoLanguageManager = {
        return self.createLanguageService()
    }()
    
    // MARK: - Helpers
    public lazy var ko_deviceInfoHelper: KoDeviceInfoHelper = {
        return self.createDeviceInfoHelper()
    }()
    
    private init() {
    }
    
    // MARK: - Factory (creation delegated from lazy properties)
    private func createNetworkClient() -> KoNetworkClient {
        let instance = KoNetworkClient()
        return instance
    }
    
    private func createEncryption() -> KoEncryption {
        let instance = KoEncryption()
        return instance
    }
    
    private func createKeychain() -> KoKeychain {
        let instance = KoKeychain()
        return instance
    }
    
    private func createUserRepository() -> KoUserRepository {
        let instance = KoUserRepository()
        return instance
    }
    
    private func createConfigRepository() -> KoConfigRepository {
        let instance = KoConfigRepository()
        return instance
    }
    
    private func createOrderRepository() -> KoOrderRepository {
        let instance = KoOrderRepository()
        return instance
    }
    
    private func createAuthService() -> KoAuthService {
        let instance = KoAuthService()
        return instance
    }
    
    private func createConfigService() -> KoConfigService {
        let instance = KoConfigService()
        return instance
    }
    
    private func createIAPService() -> KoIAPService {
        let instance = KoIAPService()
        return instance
    }
    
    private func createAnalyticsService() -> KoAnalyticsManager {
        let instance = KoAnalyticsManager()
        return instance
    }
    
    private func createLanguageService() -> KoLanguageManager {
        let instance = KoLanguageManager()
        return instance
    }
    
    private func createDeviceInfoHelper() -> KoDeviceInfoHelper {
        let instance = KoDeviceInfoHelper()
        return instance
    }
}
