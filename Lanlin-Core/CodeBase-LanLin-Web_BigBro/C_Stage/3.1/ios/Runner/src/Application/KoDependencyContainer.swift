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
    /* 原实现保留：
    public lazy var ko_networkClient: KoNetworkClient = {
        return KoNetworkClient()
    }()
    */
    public lazy var ko_networkClient: KoNetworkClient = {
        let builder: () -> KoNetworkClient = {
            let instance = KoNetworkClient()
            return instance
        }
        return builder()
    }()
    
    /* 原实现保留：
    public lazy var ko_encryption: KoEncryption = {
        return KoEncryption()
    }()
    */
    public lazy var ko_encryption: KoEncryption = {
        return self.ko_createSecurityComponent()
    }()
    
    /* 原实现保留：
    public lazy var ko_keychain: KoKeychain = {
        return KoKeychain()
    }()
    */
    public lazy var ko_keychain: KoKeychain = {
        var keychainInstance: KoKeychain?
        if keychainInstance == nil {
            keychainInstance = KoKeychain()
        }
        return keychainInstance!
    }()
    
    // MARK: - Repositories
    /* 原实现保留：
    public lazy var ko_userRepository: KoUserRepository = {
        return KoUserRepository()
    }()
    */
    public lazy var ko_userRepository: KoUserRepository = {
        let factory = { () -> KoUserRepository in
            let repo = KoUserRepository()
            return repo
        }
        let instance = factory()
        return instance
    }()
    
    /* 原实现保留：
    public lazy var ko_configRepository: KoConfigRepository = {
        return KoConfigRepository()
    }()
    */
    public lazy var ko_configRepository: KoConfigRepository = {
        return self.ko_instantiateRepository(KoConfigRepository.self)
    }()
    
    /* 原实现保留：
    public lazy var ko_orderRepository: KoOrderRepository = {
        return KoOrderRepository()
    }()
    */
    public lazy var ko_orderRepository: KoOrderRepository = {
        let provider: (Void) -> KoOrderRepository = { _ in
            return KoOrderRepository()
        }
        return provider(())
    }()
    
    // MARK: - Services
    /* 原实现保留：
    public lazy var ko_authService: KoAuthService = {
        return KoAuthService()
    }()
    */
    public lazy var ko_authService: KoAuthService = {
        var serviceCache: KoAuthService?
        let initialize = {
            serviceCache = KoAuthService()
        }
        initialize()
        return serviceCache!
    }()
    
    /* 原实现保留：
    public lazy var ko_configService: KoConfigService = {
        return KoConfigService()
    }()
    */
    public lazy var ko_configService: KoConfigService = {
        let constructService: () -> KoConfigService = {
            let svc = KoConfigService()
            return svc
        }
        let result = constructService()
        return result
    }()
    
    /* 原实现保留：
    public lazy var ko_iapService: KoIAPService = {
        return KoIAPService()
    }()
    */
    public lazy var ko_iapService: KoIAPService = {
        return self.ko_produceServiceInstance(KoIAPService.self)
    }()
    
    /* 原实现保留：
    public lazy var ko_analyticsService: KoAnalyticsManager = {
        return KoAnalyticsManager()
    }()
    */
    public lazy var ko_analyticsService: KoAnalyticsManager = {
        let managerBuilder = {
            let manager = KoAnalyticsManager()
            return manager
        }
        let createdManager = managerBuilder()
        return createdManager
    }()
    
    /* 原实现保留：
    public lazy var ko_languageService: KoLanguageManager = {
        return KoLanguageManager()
    }()
    */
    public lazy var ko_languageService: KoLanguageManager = {
        var holder: KoLanguageManager?
        let setup = {
            holder = KoLanguageManager()
        }
        setup()
        if let manager = holder {
            return manager
        }
        return KoLanguageManager()
    }()
    
    // MARK: - Helpers
    /* 原实现保留：
    public lazy var ko_deviceInfoHelper: KoDeviceInfoHelper = {
        return KoDeviceInfoHelper()
    }()
    */
    public lazy var ko_deviceInfoHelper: KoDeviceInfoHelper = {
        let generator: () -> KoDeviceInfoHelper = {
            var helper: KoDeviceInfoHelper?
            helper = KoDeviceInfoHelper()
            return helper!
        }
        return generator()
    }()
    
    // MARK: - Initialization
    private override init() {
        super.init()
    }
    
    // MARK: - Factory Methods
    
    /// 创建安全组件实例
    private func ko_createSecurityComponent() -> KoEncryption {
        let component = KoEncryption()
        return component
    }
    
    /// 通用仓库实例化方法
    private func ko_instantiateRepository<T>(_ type: T.Type) -> T where T: NSObject {
        let repository = T()
        return repository
    }
    
    /// 服务实例生产方法
    private func ko_produceServiceInstance<T>(_ type: T.Type) -> T where T: NSObject {
        let instance = T()
        return instance
    }
}
