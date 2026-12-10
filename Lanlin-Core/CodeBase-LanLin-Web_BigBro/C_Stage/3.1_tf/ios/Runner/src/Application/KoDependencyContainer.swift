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
    
    // MARK: - 服务实例缓存
    private var ko_serviceRegistry: [String: Any] = [:]
    private var ko_factoryRegistry: [String: () -> Any] = [:]
    
    private init() {
        ko_registerAllFactories()
    }
    
    // MARK: - Core Services
    public var ko_networkClient: KoNetworkClient {
        return ko_obtainService(KoNetworkClient.self)
    }
    
    // MARK: - Security
    public var ko_encryption: KoEncryption {
        return ko_obtainService(KoEncryption.self)
    }
    
    public var ko_keychain: KoKeychain {
        return ko_obtainService(KoKeychain.self)
    }
    
    // MARK: - Repositories
    public var ko_userRepository: KoUserRepository {
        return ko_obtainService(KoUserRepository.self)
    }
    
    public var ko_configRepository: KoConfigRepository {
        return ko_obtainService(KoConfigRepository.self)
    }
    
    // MARK: - Services
    public var ko_authService: KoAuthService {
        return ko_obtainService(KoAuthService.self)
    }
    
    public var ko_configService: KoConfigService {
        return ko_obtainService(KoConfigService.self)
    }
    
    public var ko_analyticsService: KoAnalyticsManager {
        return ko_obtainService(KoAnalyticsManager.self)
    }
    
    public var ko_languageService: KoLanguageManager {
        return ko_obtainService(KoLanguageManager.self)
    }
    
    // MARK: - 服务注册
    /// 注册所有服务工厂
    private func ko_registerAllFactories() {
        ko_factoryRegistry[String(describing: KoNetworkClient.self)] = { KoNetworkClient() }
        ko_factoryRegistry[String(describing: KoEncryption.self)] = { KoEncryption() }
        ko_factoryRegistry[String(describing: KoKeychain.self)] = { KoKeychain() }
        ko_factoryRegistry[String(describing: KoUserRepository.self)] = { KoUserRepository() }
        ko_factoryRegistry[String(describing: KoConfigRepository.self)] = { KoConfigRepository() }
        ko_factoryRegistry[String(describing: KoAuthService.self)] = { KoAuthService() }
        ko_factoryRegistry[String(describing: KoConfigService.self)] = { KoConfigService() }
        ko_factoryRegistry[String(describing: KoAnalyticsManager.self)] = { KoAnalyticsManager() }
        ko_factoryRegistry[String(describing: KoLanguageManager.self)] = { KoLanguageManager() }
    }
    
    // MARK: - 服务解析
    /// 通用服务获取器，实现服务定位器模式
    private func ko_obtainService<T>(_ serviceType: T.Type) -> T {
        let identifier = String(describing: serviceType)
        if let existing = ko_serviceRegistry[identifier] as? T {
            return existing
        }
        guard let factoryClosure = ko_factoryRegistry[identifier] else {
            fatalError("Service not registered: " + identifier)
        }
        let newInstance = factoryClosure()
        ko_serviceRegistry[identifier] = newInstance
        guard let typedInstance = newInstance as? T else {
            fatalError("Type mismatch for service: " + identifier)
        }
        return typedInstance
    }
}
